@echo off
chcp 65001 >nul
cd /d "%~dp0"
set PYTHONUTF8=1
set PYTHONIOENCODING=utf-8

python "%~dp0run_app.py"
if errorlevel 1 (
    echo.
    echo Start failed. Please run:
    echo python -m pip install -r requirements.txt
    echo.
    pause
)
