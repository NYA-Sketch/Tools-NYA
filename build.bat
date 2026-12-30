@echo off
setlocal
cd /d "%~dp0"
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\build.ps1" %*
set "EXITCODE=%ERRORLEVEL%"
if not "%EXITCODE%"=="0" (
    echo.
    echo [BatchRenamer] Build failed. Exit code: %EXITCODE%
) else (
    echo.
    echo [BatchRenamer] Build complete. See the release directory.
)
exit /b %EXITCODE%
