@echo off
setlocal

cd /d "%~dp0"

if not exist "dist\WaterNetworkSimulator.exe" (
    call build_exe.bat
    if errorlevel 1 exit /b 1
)

where iscc >nul 2>nul
if errorlevel 1 (
    echo Inno Setup is not installed or ISCC.exe is not in PATH.
    echo Install Inno Setup, then run this file again.
    echo Download: https://jrsoftware.org/isinfo.php
    exit /b 1
)

iscc installer.iss
if errorlevel 1 (
    echo Installer build failed.
    exit /b 1
)

echo.
echo Installer complete:
echo installer_output\WaterNetworkSimulatorSetup.exe

endlocal
