@echo off
chcp 65001 >nul 2>&1
title 优优智能语音中控
echo.
echo  ╔══════════════════════════════════════╗
echo  ║   优优 · 智能语音中控  启动器        ║
echo  ╚══════════════════════════════════════╝
echo.

:: 检查 Python
python --version >nul 2>&1
if errorlevel 1 (
    echo [错误] 未检测到 Python，请先安装 Python 3.9+
    pause
    exit /b 1
)

:: 检查 ADB
adb version >nul 2>&1
if errorlevel 1 (
    echo [警告] 未检测到 ADB，设备控制功能将不可用
    echo         请安装 Android SDK Platform Tools 并加入 PATH
    echo.
)

:: 进入项目目录
cd /d "%~dp0"

:: 检查虚拟环境
if not exist "venv\Scripts\activate.bat" (
    echo [信息] 首次运行，正在创建虚拟环境...
    python -m venv venv
    if errorlevel 1 (
        echo [错误] 创建虚拟环境失败
        pause
        exit /b 1
    )
)

:: 激活虚拟环境
call venv\Scripts\activate.bat

:: 检查依赖
echo [信息] 检查依赖...
pip show flask >nul 2>&1
if errorlevel 1 (
    echo [信息] 正在安装依赖（首次约 2-5 分钟）...
    pip install -r requirements.txt -q
    echo [信息] 依赖安装完成
)

:: 启动 Web UI
echo.
echo [信息] 正在启动 Web UI...
echo        浏览器访问: http://127.0.0.1:5000
echo        按 Ctrl+C 停止
echo.
python web_ui\app.py

pause
