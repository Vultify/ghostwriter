@echo off
rem Developer setup for a git checkout of Ghostwriter: its own Python in .python, its packages in .venv, and the
rem whisper.cpp speech engine in .whisper-cpp, all inside this folder. Safe to run again; it skips what's already done.
rem Then start it with: .venv\Scripts\python -m ghostwriter
rem
rem This isn't how people install Ghostwriter: they run Ghostwriter-Setup.exe from the latest release, which
rem scripts\build_setup.ps1 builds. That build reads WHISPER_CPP_VERSION, _SHA256, and _URL from this file too.
rem For testing: GHOSTWRITER_WHISPER_CPP_ZIP installs whisper.cpp from a local zip (unchecked, so a new build can
rem be tried before it's published) instead of downloading it.
setlocal
title Ghostwriter developer setup
cd /d "%~dp0"

set "RESULT=1"
set "UV_VERSION=0.13.5"
set "UV_SHA256=a38b8d1902b7cfbc76b423ba1bb456f623f42064cdc72628b6075b89afd1019a"
set "UV=%~dp0.tools\uv.exe"
set "UV_PYTHON_INSTALL_DIR=%~dp0.python"
set "UV_NO_CACHE=1"
set "WHISPER_CPP_VERSION=v1.9.5"
set "WHISPER_CPP_SHA256=48214d4555f1400d1c1bb7ccfa861c1b835b7ea02172d72cd93fccb663b6973f"
set "WHISPER_CPP_URL=https://github.com/Vultify/ghostwriter/releases/download/whisper-cpp-%WHISPER_CPP_VERSION%/whisper-cpp-%WHISPER_CPP_VERSION%-vulkan-x64.zip"

echo.
echo   Ghostwriter developer setup
echo   ===========================
echo   For a git checkout. To install Ghostwriter normally, run Ghostwriter-Setup.exe from the latest release.
echo.

if exist "%UV%" goto have_uv
echo   [1/4] Downloading uv, the tool that installs Python and packages...
powershell -NoProfile -Command "$ErrorActionPreference = 'Stop'; $ProgressPreference = 'SilentlyContinue'; [Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12; $zip = Join-Path $env:TEMP 'ghostwriter-uv.zip'; Invoke-WebRequest 'https://github.com/astral-sh/uv/releases/download/%UV_VERSION%/uv-x86_64-pc-windows-msvc.zip' -OutFile $zip; if ((Get-FileHash $zip -Algorithm SHA256).Hash -ne '%UV_SHA256%') { Remove-Item $zip; throw 'The uv download does not match its checksum, so it was not used.' }; Expand-Archive $zip -DestinationPath '.tools' -Force; Remove-Item $zip"
if errorlevel 1 goto failed
:have_uv

if exist ".venv\Scripts\python.exe" goto have_python
echo   [2/4] Installing Python 3.11 into this folder...
"%UV%" venv .venv --python 3.11 --managed-python
if errorlevel 1 goto failed
:have_python

rem The lock file holds the exact package versions Ghostwriter was tested with, and their checksums. Syncing also
rem removes packages that aren't in it, like the test tools (see the README to add them back).
echo   [3/4] Installing Ghostwriter's packages. The first time this downloads about 100 MB...
"%UV%" pip sync --python .venv\Scripts\python.exe --require-hashes requirements-windows.lock
if errorlevel 1 goto failed

findstr /x /c:"%WHISPER_CPP_VERSION%" ".whisper-cpp\VERSION.txt" >nul 2>&1
if not errorlevel 1 goto have_whisper_cpp
echo   [4/4] Downloading whisper.cpp, the speech engine...
powershell -NoProfile -Command "$ErrorActionPreference = 'Stop'; $ProgressPreference = 'SilentlyContinue'; [Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12; $zip = Join-Path $env:TEMP 'ghostwriter-whisper-cpp.zip'; if ($env:GHOSTWRITER_WHISPER_CPP_ZIP) { Copy-Item -LiteralPath $env:GHOSTWRITER_WHISPER_CPP_ZIP -Destination $zip } else { Invoke-WebRequest '%WHISPER_CPP_URL%' -OutFile $zip }; if (-not $env:GHOSTWRITER_WHISPER_CPP_ZIP -and (Get-FileHash $zip -Algorithm SHA256).Hash -ne '%WHISPER_CPP_SHA256%') { Remove-Item $zip; throw 'The whisper.cpp download does not match its checksum, so it was not used.' }; if (Test-Path '.whisper-cpp') { Remove-Item '.whisper-cpp' -Recurse -Force }; Expand-Archive $zip -DestinationPath '.whisper-cpp' -Force; Remove-Item $zip"
if errorlevel 1 goto failed
:have_whisper_cpp

set "RESULT=0"
echo.
echo   All set! Start Ghostwriter from this folder with:
echo     .venv\Scripts\python -m ghostwriter
echo   Only one copy runs at a time, so quit an installed Ghostwriter first.
goto done

:failed
echo.
echo   Setup ran into a problem; the message above says what went wrong.
echo   Check your internet connection and run install.bat again. It picks up where it left off.

:done
echo.
pause
endlocal & exit /b %RESULT%
