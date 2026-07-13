@echo off
chcp 65001 >nul
cd /d "%~dp0"
set PYTHONUTF8=1
set PYTHONIOENCODING=utf-8
set NL2SQL_DEFAULT_DATA_SOURCE=official

echo ============================================
echo   NL2SQL 商品问答系统 - 正式竞赛模式
echo   统一主程序 app.py / 官方 8 表数据源
echo ============================================
echo.

python -m streamlit run app.py --server.headless false
if errorlevel 1 (
    echo.
    echo 启动失败，请先运行：python -m pip install -r requirements.txt
    pause
)
