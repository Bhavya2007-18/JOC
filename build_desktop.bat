@echo off
setlocal
cd /d "%~dp0"

set "PATH=%SystemRoot%\System32;%SystemRoot%;%SystemRoot%\System32\Wbem;%SystemRoot%\System32\WindowsPowerShell\v1.0;%ProgramFiles%\nodejs;%LOCALAPPDATA%\Programs\nodejs;%APPDATA%\npm;%PATH%"

set "PYTHON_EXE="
if exist ".venv\Scripts\python.exe" (
    set "PYTHON_EXE=%~dp0.venv\Scripts\python.exe"
) else if exist "backend\venv\Scripts\python.exe" (
    set "PYTHON_EXE=%~dp0backend\venv\Scripts\python.exe"
) else (
    set "PYTHON_EXE=python"
)

echo ============================================================
echo   JOC - The Sentinel Engine :: Windows Desktop .EXE Builder
echo ============================================================
echo Using Python: %PYTHON_EXE%

"%PYTHON_EXE%" "%~dp0build_desktop.py" --install-deps %*
if errorlevel 1 (
    echo.
    echo [ERROR] Desktop build failed. Full details saved to:
    echo         %~dp0build_desktop.log
    pause
    exit /b 1
)

echo.
echo Executable ready at: %~dp0dist\JOC_Sentinel.exe
pause
