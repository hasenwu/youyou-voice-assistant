@echo off
chcp 65001 >nul 2>&1
echo.
echo  ╔══════════════════════════════════════╗
echo  ║   优优 · 语音中控  打包构建工具     ║
echo  ╚══════════════════════════════════════╝
echo.

:: 检查 Python
python --version >nul 2>&1
if errorlevel 1 (
    echo [错误] 未检测到 Python
    pause
    exit /b 1
)

cd /d "%~dp0"

echo [1/5] 清理旧构建...
if exist "dist" rmdir /s /q dist
mkdir dist\youyou-voice-assistant

echo [2/5] 复制项目文件...
:: 复制核心模块
for %%f in (
    adb_executor.py
    asr_inference.py
    asr_inference_onnx.py
    chat_ui.py
    command_mapper.py
    control_panel.py
    main_controller.py
    tts_speak.py
    voice_listener.py
    config.json
    start.bat
    requirements.txt
) do (
    if exist "%%f" copy /y "%%f" "dist\youyou-voice-assistant\" >nul
)

:: 复制目录
echo     复制 web_ui...
xcopy /e /i /q /y "web_ui\templates" "dist\youyou-voice-assistant\web_ui\templates" >nul
xcopy /e /i /q /y "web_ui\static" "dist\youyou-voice-assistant\web_ui\static" >nul
copy /y "web_ui\app.py" "dist\youyou-voice-assistant\web_ui\" >nul

echo     复制模型文件...
if exist "conformer_finetuned\best_model.pt" (
    mkdir "dist\youyou-voice-assistant\conformer_finetuned"
    copy /y "conformer_finetuned\best_model.pt" "dist\youyou-voice-assistant\conformer_finetuned\" >nul
)

echo     复制 TTS 缓存...
if exist "tts_output" (
    xcopy /e /i /q /y "tts_output" "dist\youyou-voice-assistant\tts_output" >nul
)

echo     复制图标资源...
for %%f in (icon_youyou_logo.png icon_youyou_logo_inverted.png icon_youyou_image.jpg) do (
    if exist "%%f" copy /y "%%f" "dist\youyou-voice-assistant\" >nul
)

echo [3/5] 创建虚拟环境并安装依赖...
python -m venv "dist\youyou-voice-assistant\venv"
call "dist\youyou-voice-assistant\venv\Scripts\activate.bat"
pip install -r requirements.txt -q 2>nul
deactivate

echo [4/5] 生成使用说明...
(
echo 优优智能语音中控 - 使用说明
echo ================================
echo.
echo 启动方式：双击 start.bat
echo.
echo 首次运行会自动：
echo   1. 创建 Python 虚拟环境
echo   2. 安装所有依赖
echo.
echo 前提条件：
echo   - Python 3.9+ 已安装并加入 PATH
echo   - ADB 已安装并加入 PATH（用于设备控制）
echo   - 设备与电脑在同一局域网
) > "dist\youyou-voice-assistant\使用说明.txt"

echo [5/5] 打包完成！
echo.
echo 输出目录: dist\youyou-voice-assistant\
echo.

:: 询问是否压缩为 zip
set /p zip="是否压缩为 ZIP 文件？(y/n): "
if /i "%zip%"=="y" (
    echo 正在压缩...
    powershell -command "Compress-Archive -Path 'dist\youyou-voice-assistant\*' -DestinationPath 'dist\youyou-voice-assistant.zip' -Force"
    echo 已生成: dist\youyou-voice-assistant.zip
)

echo.
pause
