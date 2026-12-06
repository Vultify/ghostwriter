# Builds Ghostwriter-Setup.exe from this checkout: a setup with its own Python, the exact tested packages,
# Ghostwriter, and whisper.cpp. It goes on each GitHub release under that name.
#
#   powershell -ExecutionPolicy Bypass -File scripts\build_setup.ps1
#
# It builds in .tools\setup and leaves the setup there. Building needs uv (on the PATH, or in .tools\ from
# install.bat); it downloads Inno Setup into .tools\innosetup by itself, checked against its checksum.
#
# GHOSTWRITER_AS_VERSION=1.9.9 builds it calling itself that version, so Check for updates on it finds the real
# release and runs the whole update.

$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'  # downloads are far faster without the progress bar
$project = Split-Path -Parent $PSScriptRoot
$build = Join-Path $project '.tools\setup'
$stage = Join-Path $build 'stage'
$downloads = Join-Path $project '.tools\download'
$innoSetup = Join-Path $project '.tools\innosetup'
$iscc = Join-Path $innoSetup 'ISCC.exe'

# Inno Setup, the tool that makes the setup, pinned and checked.
$innoSetupUrl = 'https://github.com/jrsoftware/issrc/releases/download/is-7_1_1/innosetup-7.1.1-x64.exe'
$innoSetupSha256 = '8a5a6711c3766a6e5fb74f280ba0e3551e719ce94538d901fdbd1f8f9920b3f0'

function Check($step) {
    if ($LASTEXITCODE -ne 0) { throw "$step failed (exit code $LASTEXITCODE)" }
}

# Downloaded once, and refused unless it matches.
function Fetch($url, $sha256, $file) {
    if ((Test-Path -LiteralPath $file) -and (Get-FileHash -LiteralPath $file -Algorithm SHA256).Hash -eq $sha256) {
        return
    }
    New-Item -ItemType Directory -Force -Path (Split-Path -Parent $file) | Out-Null
    Invoke-WebRequest $url -OutFile "$file.part" -UseBasicParsing
    if ((Get-FileHash -LiteralPath "$file.part" -Algorithm SHA256).Hash -ne $sha256) {
        Remove-Item -LiteralPath "$file.part"
        throw "$url didn't match its checksum"
    }
    Move-Item -LiteralPath "$file.part" -Destination $file -Force
}

# A value set in another file, so the setup uses the same Python and whisper.cpp as the other installs.
function Read-Setting($file, $pattern) {
    $match = Select-String -LiteralPath (Join-Path $project $file) -Pattern $pattern
    if (-not $match) { throw "Couldn't find $pattern in $file" }
    return $match.Matches[0].Groups[1].Value
}

$pythonVersion = Read-Setting 'packaging\arch\PKGBUILD' '^_python=([0-9.]+)'
$whisperUrl = Read-Setting 'install.bat' 'set "WHISPER_CPP_URL=(.+)"'
$whisperVersion = Read-Setting 'install.bat' 'set "WHISPER_CPP_VERSION=(.+)"'
$whisperSha256 = Read-Setting 'install.bat' 'set "WHISPER_CPP_SHA256=(.+)"'
$whisperUrl = $whisperUrl.Replace('%WHISPER_CPP_VERSION%', $whisperVersion)

$uv = Join-Path $project '.tools\uv.exe'
if (-not (Test-Path -LiteralPath $uv)) {
    $uv = (Get-Command uv -ErrorAction SilentlyContinue).Source
    if (-not $uv) { throw 'Building needs uv: run install.bat first, or install uv' }
}

if (-not (Test-Path -LiteralPath $iscc)) {
    $installer = Join-Path $downloads 'innosetup-7.1.1-x64.exe'
    Fetch $innoSetupUrl $innoSetupSha256 $installer
    # Portable, so it lives in .tools\ and isn't installed on the PC.
    $arguments = "/VERYSILENT /SUPPRESSMSGBOXES /NORESTART /CURRENTUSER /PORTABLE=1 /DIR=`"$innoSetup`""
    $process = Start-Process -FilePath $installer -ArgumentList $arguments -Wait -PassThru
    if ($process.ExitCode -ne 0 -or -not (Test-Path -LiteralPath $iscc)) { throw "Couldn't set up Inno Setup" }
}

# Ghostwriter itself: the files git knows about, uncommitted ones included so a change can be tried before it's
# committed. A release must be built from a clean checkout, so this says when it isn't.
if (Test-Path -LiteralPath $stage) { Remove-Item -LiteralPath $stage -Recurse -Force }
New-Item -ItemType Directory -Force -Path $stage | Out-Null
if (git -C $project status --porcelain) {
    Write-Warning 'Building with uncommitted changes. Build a release from a clean checkout.'
}
$files = git -C $project ls-files --cached --others --exclude-standard -- ghostwriter dictionary.example.txt LICENSE
Check 'Listing the files'
foreach ($file in $files) {
    $from = Join-Path $project $file
    if (-not (Test-Path -LiteralPath $from -PathType Leaf)) { continue }  # deleted but not yet committed
    $to = Join-Path $stage $file
    New-Item -ItemType Directory -Force -Path (Split-Path -Parent $to) | Out-Null
    Copy-Item -LiteralPath $from -Destination $to
}
$init = Join-Path $stage 'ghostwriter\__init__.py'
if ($env:GHOSTWRITER_AS_VERSION) {
    (Get-Content -LiteralPath $init -Raw) -replace '(?m)^__version__ = "[^"]*"', "__version__ = `"$env:GHOSTWRITER_AS_VERSION`"" |
        Set-Content -LiteralPath $init -NoNewline -Encoding utf8
}
$version = (Select-String -LiteralPath $init -Pattern '^__version__ = "(.+)"$').Matches[0].Groups[1].Value
# Tells Ghostwriter it was installed by the setup (paths.SETUP_MARKER), so my files live in %APPDATA%\Ghostwriter.
Set-Content -LiteralPath (Join-Path $stage '.setup-install') -Value $version -Encoding ascii

# Its own Python, with the exact package versions the tests passed with, each checked against its checksum.
$env:UV_CACHE_DIR = Join-Path $build 'uv-cache'
$env:UV_PYTHON_INSTALL_DIR = Join-Path $build 'uv-python'
$env:UV_PYTHON_INSTALL_BIN = '0'
$env:PYTHONDONTWRITEBYTECODE = '1'  # compiled once at the end instead
& $uv python install --quiet $pythonVersion
Check 'Installing Python'
$buildPython = & $uv python find --managed-python $pythonVersion
Check 'Finding Python'
$python = Join-Path $stage 'python'
Copy-Item -LiteralPath (Split-Path -Parent $buildPython) -Destination $python -Recurse
$stagePython = Join-Path $python 'python.exe'
# Syncing also takes out pip and setuptools, which Ghostwriter never uses.
& $uv pip sync --quiet --python $stagePython --break-system-packages --require-hashes (Join-Path $project 'requirements-windows.lock')
Check 'Installing the packages'
# Python's own tests and its Tk windows are never used, and the helper programs pip made name this build's folder.
foreach ($unused in 'Lib\test', 'Lib\idlelib', 'Lib\tkinter', 'Lib\turtledemo', 'tcl', 'Scripts', 'include', 'libs',
                    'DLLs\_tkinter.pyd', 'DLLs\tcl86t.dll', 'DLLs\tk86t.dll') {
    $path = Join-Path $python $unused
    if (Test-Path -LiteralPath $path) { Remove-Item -LiteralPath $path -Recurse -Force }
}
# Puts the program folder on Python's path, so Ghostwriter loads from any working folder.
Set-Content -LiteralPath (Join-Path $python 'Lib\site-packages\ghostwriter-program.pth') -Value '..\..\..' -Encoding ascii

# The speech engine: the same build of whisper.cpp install.bat downloads, server only.
$whisperZip = Join-Path $downloads "whisper-cpp-$whisperVersion-vulkan-x64.zip"
Fetch $whisperUrl $whisperSha256 $whisperZip
$whisper = Join-Path $stage '.whisper-cpp'
Expand-Archive -LiteralPath $whisperZip -DestinationPath $whisper
Remove-Item -LiteralPath (Join-Path $whisper 'whisper-cli.exe') -ErrorAction SilentlyContinue

& $stagePython -m compileall -q -j 0 (Join-Path $stage 'ghostwriter') (Join-Path $python 'Lib')
Check 'Compiling'

$output = Join-Path $build 'Ghostwriter-Setup.exe'
if (Test-Path -LiteralPath $output) { Remove-Item -LiteralPath $output }
& $iscc /Q "/DAppVersion=$version" "/DStage=$stage" "/DOutput=$build" (Join-Path $project 'packaging\windows\ghostwriter.iss')
Check 'Making the setup'
$size = [math]::Round((Get-Item -LiteralPath $output).Length / 1MB)
$sha256 = (Get-FileHash -LiteralPath $output -Algorithm SHA256).Hash.ToLower()
Write-Host "Built Ghostwriter $version`: $output ($size MB, SHA-256 $sha256)"
