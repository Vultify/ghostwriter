# Installs or updates Ghostwriter on Windows by running the latest Ghostwriter-Setup.exe. Copies installed with the
# old one-line command (version 1.7.0 and earlier) run this from Check for updates, so it's how they move to the setup:
#
#   irm https://raw.githubusercontent.com/Vultify/ghostwriter/main/get.ps1 | iex
#
# It downloads the setup from the latest release, checks it against the checksum GitHub publishes, and runs it
# without its screens. The setup closes the old copy, installs the new one in %LOCALAPPDATA%\Programs\Ghostwriter,
# and starts it. The new copy then moves your settings, dictionary, and history out of the old folder into
# %APPDATA%\Ghostwriter, and removes the old program files.
#
# Remove this file once nobody can be on 1.7.0 anymore. GHOSTWRITER_SETUP runs a local setup instead, for testing.

& {
    $ErrorActionPreference = 'Stop'
    $ProgressPreference = 'SilentlyContinue'  # downloads are far faster without the progress bar
    [Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12

    $repo = 'Vultify/ghostwriter'
    $fileName = 'Ghostwriter-Setup.exe'

    function Say($text) { Write-Host "  $text" }

    Write-Host ''
    Say 'Ghostwriter installer'
    Say '====================='

    $work = Join-Path ([IO.Path]::GetTempPath()) ('ghostwriter-' + [guid]::NewGuid().ToString('N'))
    New-Item -ItemType Directory -Path $work | Out-Null
    try {
        $setup = Join-Path $work $fileName
        if ($env:GHOSTWRITER_SETUP) {
            Copy-Item -LiteralPath $env:GHOSTWRITER_SETUP -Destination $setup
        } else {
            Say 'Finding the latest version...'
            $release = Invoke-RestMethod "https://api.github.com/repos/$repo/releases/latest"
            $asset = $release.assets | Where-Object { $_.name -eq $fileName } | Select-Object -First 1
            if (-not $asset) { throw "the latest release doesn't have $fileName yet" }
            $digest = [string]$asset.digest
            if (-not $digest.StartsWith('sha256:')) { throw "GitHub didn't say the setup's checksum, so it wasn't downloaded" }
            Say "Downloading Ghostwriter $($release.tag_name.TrimStart('v'))..."
            Invoke-WebRequest $asset.browser_download_url -OutFile $setup -UseBasicParsing
            if ((Get-FileHash -LiteralPath $setup -Algorithm SHA256).Hash -ne $digest.Substring(7)) {
                throw "the download didn't match its checksum, so it wasn't used"
            }
        }

        # 1.7.0's Check for updates opens this window inside its own folder. Step out of it, or the window's hold on
        # it would keep the new copy from removing that folder once your files have moved out.
        Set-Location -LiteralPath $work
        [Environment]::CurrentDirectory = $work

        Say 'Installing. Ghostwriter closes now, and starts again in the tray when it is done...'
        # Waiting on the setup alone: Start-Process -Wait would also wait for the Ghostwriter it starts.
        $process = Start-Process -FilePath $setup -ArgumentList '/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART' -PassThru
        $null = $process.Handle  # without this, Windows PowerShell never learns the exit code
        $process.WaitForExit()
        if ($process.ExitCode -ne 0) { throw "the setup stopped with code $($process.ExitCode)" }

        Write-Host ''
        Say 'Done! Ghostwriter is installed, and it is starting now; look for the ghost by the clock.'
        Say 'It is listed in Settings > Apps > Installed apps, and Check for updates keeps it up to date.'
    } catch {
        Say "Something went wrong: $($_.Exception.Message)"
        Say "Check your internet connection and try again, or download $fileName from"
        Say "https://github.com/$repo/releases/latest"
    } finally {
        Set-Location -LiteralPath ([IO.Path]::GetTempPath())  # out of $work, so it can go
        [Environment]::CurrentDirectory = [IO.Path]::GetTempPath()
        Remove-Item -LiteralPath $work -Recurse -Force -ErrorAction SilentlyContinue
    }
}
