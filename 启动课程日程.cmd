@echo off
setlocal
cd /d "%~dp0"
where pyw.exe >nul 2>&1
if not errorlevel 1 (
    start "" pyw.exe -3 "%~dp0desktop.py"
    exit /b
)
where pythonw.exe >nul 2>&1
if not errorlevel 1 (
    start "" pythonw.exe "%~dp0desktop.py"
    exit /b
)
if exist "D:\Python2\pythonw.exe" (
    start "" "D:\Python2\pythonw.exe" "%~dp0desktop.py"
    exit /b
)
echo Python 3.11 or later with Tkinter is required.
pause
