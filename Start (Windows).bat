@echo off
setlocal EnableExtensions
chcp 65001 >nul

cd /d "%~dp0"
set "SCRIPT_DIR=%CD%"

echo ==========================================
echo   Term Finder (100%% Offline)
echo ==========================================

set "PYTHON_CMD="

where py >nul 2>&1
if %ERRORLEVEL%==0 (
    py -3 -c "import sys, tkinter; sys.exit(0 if sys.version_info >= (3, 10) else 1)" >nul 2>&1
    if %ERRORLEVEL%==0 set "PYTHON_CMD=py -3"
)

if not defined PYTHON_CMD (
    where python >nul 2>&1
    if %ERRORLEVEL%==0 (
        python -c "import sys, tkinter; sys.exit(0 if sys.version_info >= (3, 10) else 1)" >nul 2>&1
        if %ERRORLEVEL%==0 set "PYTHON_CMD=python"
    )
)

if not defined PYTHON_CMD (
    where python3 >nul 2>&1
    if %ERRORLEVEL%==0 (
        python3 -c "import sys, tkinter; sys.exit(0 if sys.version_info >= (3, 10) else 1)" >nul 2>&1
        if %ERRORLEVEL%==0 set "PYTHON_CMD=python3"
    )
)

if not defined PYTHON_CMD (
    echo.
    echo ERROR: Python 3.10 or newer with Tkinter was not found on this PC.
    echo.
    echo Download and install Python for Windows from:
    echo   https://www.python.org/downloads/windows/
    echo.
    echo IMPORTANT: During installation, check the box
    echo "Add python.exe to PATH" before clicking "Install Now".
    echo.
    powershell -NoProfile -Command "Add-Type -AssemblyName PresentationFramework; [System.Windows.MessageBox]::Show('Python 3.10 or newer was not found on this PC.' + [Environment]::NewLine + [Environment]::NewLine + 'Download and install Python from:' + [Environment]::NewLine + 'https://www.python.org/downloads/windows/' + [Environment]::NewLine + [Environment]::NewLine + 'IMPORTANT: Check ""Add python.exe to PATH"" during setup, then double-click Start (Windows).bat again.', 'Python Required - Term Finder', 'OK', 'Warning')" >nul 2>&1
    pause
    exit /b 1
)

set "VENV_DIR=%SCRIPT_DIR%\.venv"
set "VENV_PY=%VENV_DIR%\Scripts\python.exe"
set "VENV_PYW=%VENV_DIR%\Scripts\pythonw.exe"

if not exist "%VENV_PY%" (
    echo First run: creating local virtual environment in .venv...
    %PYTHON_CMD% -m venv "%VENV_DIR%"
    if errorlevel 1 (
        echo ERROR: Could not create virtual environment .venv.
        pause
        exit /b 1
    )
)

"%VENV_PY%" -c "import pymupdf, openpyxl, docx" >nul 2>&1
if errorlevel 1 (
    echo Installing local dependencies ^(PyMuPDF, openpyxl, python-docx^)...
    echo ^(Internet is only needed on this first run; afterward Term Finder runs 100%% offline.^)
    "%VENV_PY%" -m pip install --upgrade pip --quiet
    "%VENV_PY%" -m pip install -r "%SCRIPT_DIR%\requirements.txt"
    if errorlevel 1 (
        echo ERROR: Failed to install dependencies. Please check your internet connection for this first-time setup.
        pause
        exit /b 1
    )
)

echo Launching Term Finder...
set "PYTHONPATH=%SCRIPT_DIR%\src"

if exist "%VENV_PYW%" (
    start "" "%VENV_PYW%" -m term_finder
) else (
    "%VENV_PY%" -m term_finder
)

exit /b 0
