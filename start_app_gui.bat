@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo ========================================
echo   NL2SQL 商品问答系统 - 桌面版
echo   (已清理缓存，带追问功能)
echo ========================================
echo.
echo 正在清理 Python 缓存...
for /d /r . %%d in (__pycache__) do @if exist "%%d" rd /s /q "%%d"
echo.
echo 正在初始化数据库...
python init_db.py
echo.
echo 启动桌面应用...
echo.
echo [使用说明]
echo   1. 先输入一个筛选条件，如 "3000以内的耳机"
echo   2. 看到按钮变为"缩小范围"后，输入追问条件
echo   3. 如 "要有降噪的" "续航大于8小时"
echo   4. 点击"重置"按钮开始新的筛选
echo.
python app_gui.py
pause
