# 智能语音中控「优优」

《数字语音处理》期末课程项目 — 基于端到端深度学习的语音控制 Android 平板系统。

## 📌 项目简介

优优是一款 PC 端智能语音助手，通过**语音指令**或**文字输入**远程控制 Android 平板。核心采用自训练 **Conformer-CTC** 端到端语音识别模型（ONNX 部署），配合 **CosyVoice 离线 WAV** 语音合成（零网络零延迟），实现唤醒词检测、36条设备指令识别、自然对话等完整交互体验。统一 ADB 执行层（线程安全 RLock + 自动重连）串联三套 UI，配置中心化（JSON）实现零代码调参。Web 前端采用 SaaS 级交互设计：**粒子背景**（30fps 节流）、**命令面板**（Ctrl+K 快捷搜索）、**Toast 通知**、**右键菜单**（弹性动画）、**侧边栏折叠**、**新消息滚动指示器**、**打字指示器**、**SVG 图标系统**、**深色模式**、**无障碍键盘导航**，以及 ADB 屏幕镜像（~0.6s 延迟）、ASR 测试与录音回放。

**考核指标**：
- ✅ 端到端自训练 ASR 模型（Conformer 架构）→ ONNX 轻量化部署
- ✅ 36 条中文语音指令（含方向性开关 + 唤醒词）
- ✅ SNR < 10dB 噪声环境识别率 ≥ 80%
- ✅ 端到端延迟 < 1 秒（PTT 按键说话 + 持久流架构）
- ✅ TTS 播报延迟 < 1ms（CosyVoice 离线 WAV 直读）

## 🏗️ 项目结构

```
speech_project/
├── adb_executor.py           # 统一 ADB 执行层（单例 + RLock 线程安全 + 自动重连）
├── config.json               # 配置中心化（设备/坐标/包名/keyevent/VAD参数）
├── asr_train.py              # Conformer-CTC 端到端训练脚本
├── asr_inference.py          # PyTorch 模型推理接口
├── asr_inference_onnx.py     # ONNX Runtime 推理接口（轻量化部署）
├── export_onnx_v2.py         # ONNX 模型导出 + 精度验证
├── verify_onnx_final.py      # ONNX vs asr_inference.py 端到端验证
├── asr_quick_test.py         # 快速验证脚本（人耳试听评估）
├── test_eval.py              # 固定种子测试集评估（纯净基线+白名单双轮）
├── command_mapper.py         # 指令别名映射 + 编辑距离模糊匹配 + 唤醒词检测
├── data_collector.py         # 语音数据采集（回车键手动控制录音）
├── noise_augment.py           # 噪声数据增强（SNR 0/5/10dB）
├── merge_browser_to_dataset.py # 浏览器录音注入训练集 + data.list 重建
├── voice_listener.py          # 麦克风监听（Silero VAD + RMS 降级 + 语音端点检测）
├── tts_speak.py              # TTS 语音播报（CosyVoice WAV 直读，降级 edge-tts）
├── tts_train.py             # CosyVoice 批量 WAV 合成脚本
├── main_controller.py        # 语音主控制器（挂载到 control_panel）
├── control_panel.py           # Tkinter 控制面板（委托给统一执行层）
├── chat_ui.py                # Tkinter 对话式 UI（委托给统一执行层）
├── tts_output/              # 预合成语音包（78+ 条 CosyVoice WAV）
├── web_ui/                   # Web 前端
│   ├── app.py                # Flask 后端（委托执行层 + 镜像/菜单/录音回放/ASR测试 API）
│   ├── templates/index.html  # 对话界面 + 镜像面板 + 命令面板 + 右键菜单 + Toast + 侧栏折叠
│   ├── static/style.css      # 设计Token + 磨砂风格 + 深色模式 + 弹性动画 + 响应式
│   └── static/script.js      # 粒子背景 + 声纹 + PTT + 镜像 + 命令面板 + Toast + 键盘导航
├── dataset/                  # 原始数据集（36指令 × 40遍）
├── dataset_augmented/        # 噪声增强数据集
├── conformer_finetuned/      # 训练产出模型权重
├── conformer_asr.onnx         # 导出的 ONNX 模型（7MB，CPU 推理 <30ms）
├── CosyVoice/                # CosyVoice 源码（阿里通义语音合成）
├── pretrained_models/        # 预训练模型（CosyVoice-300M-SFT）
├── docs/                     # 文档与实验日志
├── ptt_recordings/           # PTT 录音存档（按 V 说话的历史录音）
├── requirements.txt          # 运行时依赖（24 项）
├── start.bat                 # 一键启动脚本（自动 venv + 安装依赖）
├── build.bat                 # 打包分发脚本（复制核心文件 + ZIP）
├── requirements_training.txt # 训练依赖
└── test_mic.py               # 临时录音测试工具
```

## 🚀 快速开始

### 环境要求
- Python 3.10 / 3.11
- PyTorch >= 2.0 + CUDA（可选，CPU 也可训练）
- Windows / Linux / macOS
- ADB 已安装且在 PATH 中

### 一键启动（推荐）
```bash
# 双击 start.bat 或命令行运行
start.bat
# 自动创建 venv → 安装依赖 → 启动 Web UI
```

### 手动安装依赖
```bash
conda create -n speech_project python=3.10 -y
conda activate speech_project
pip install torch torchaudio --index-url https://download.pytorch.org/whl/cu124
pip install -r requirements_training.txt
pip install -r requirements.txt
```

### 数据采集
```bash
python data_collector.py
# 回车键手动控制：按一次开始录音，再按一次停止
# 25条指令 × 40遍 = 1000条
```

### 噪声增强
```bash
python noise_augment.py
# 1000条 → 6000条（SNR 0/5/10dB）
```

### 训练模型
```bash
python asr_train.py
# 输出: conformer_finetuned/best_model.pt
```

### 验证模型
```bash
python asr_quick_test.py
```

### 启动系统
```bash
# 首次需合成 CosyVoice 语音包（仅一次，~5分钟）
python tts_train.py

# 启动 Web 服务（自动预加载 ASR + 预热麦克风 + 预缓存 TTS）
python web_ui/app.py
# 浏览器访问 http://127.0.0.1:5000
```

### 打包分发
```bash
# 复制核心文件 + 模型 + TTS 缓存到 dist/，创建独立 venv
build.bat
# 输出: dist/youyou-voice-assistant/ （可 ZIP 压缩后交付）
```

## 📊 核心指标

| 指标 | 数值 | 备注 |
| :--- | :--- | :--- |
| 测试集准确率(纯净基线) | 100.00% | 864/864, seed=42 |
| 测试集准确率(白名单纠错) | **100.00%** | 864/864, seed=42 |
| 合法指令数 | 36条 | 固定词表，含方向开关+唤醒词 |
| ONNX 推理延迟 | <30ms | CPU, batch=1 |
| PTT 按键→采集延迟 | <10ms | V 键松手即开始采集 |
| TTS 播报延迟（缓存命中）| **<1ms** | CosyVoice WAV 直读 |

## ⚙️ 关键设计

- **统一 ADB 执行层**: `adb_executor.py` 单例 `AdbExecutor`，`threading.RLock`（可重入）串行化所有 ADB 调用；`_smart_toggle` 整个序列原子化；自动重连守护线程（定期 `adb devices` 检测 + 最多 3 次重试）
- **配置中心化**: `config.json`（93 行）覆盖设备连接、图标坐标、App 包名、keyevent 映射、toggle 映射、亮度/音量阈值、VAD 参数等；`get_config()` 线程安全双重检查锁，`reload_config()` 支持运行时热重载
- **Token级白名单纠错**: 避免字符串转换开销，编辑距离回退保证输出永远合法
- **固定种子评估**: `stratified_split(seed=42)` 确保结果100%可复现
- **字符级CTC建模**: 适配中文短指令，无需分词器
- **ONNX 轻量化部署**: 导出为 ONNX 格式（固定300帧，≈4.8s），CPU 推理延迟 <30ms，精度需 feat_lens 传实际帧数；支持浏览器录音域数据增强（`merge_browser_to_dataset.py` 注入 → `asr_train.py` 重训练 → `export_onnx_v2.py` 导出闭环）
- **持久流零延迟**: 启动时打开麦克风持久流+常驻读线程，按 V 仅切换采集标志，消除每轮 PyAudio 设备重开延迟 ~2s；启动时预热 1.5s 让硬件 AGC 稳定
- **Silero VAD 神经网络检测**: 替代 RMS 能量阈值，语音判定概率阈值 0.5；加载失败自动降级 RMS；静音 800ms 自动截断 + 最大录音 6s 防溢出；500ms 预缓冲保留说话开头
- **PTT 按键说话**: 键盘 V 键 = 说话键，松手即刻 ASR→执行；Esc 键独立强制中断
- **方向性指令幂等**: 锁屏/亮屏先通过 `dumpsys power` 检测状态再决定是否发送按键；静音/取消静音通过 `cmd audio get-stream-volume 3` 检测音乐流音量，已满足状态不按键；夜间模式三个 action 统一触发滑动翻页
- **CosyVoice 离线 TTS**: 95 条 WAV 预合成（PCM 16-bit 兼容 winsound），延迟 <1ms，无网络依赖永不哑巴；启动时 `preload_all_feedback()` 后台预生成至高 52 条高频短语 WAV；亮度/音量/静音等反馈统一使用离线 WAV，彻底消除 edge-tts 依赖
- **ADB 屏幕镜像**: 侧栏按钮开启，`adb exec-out screencap -p` PNG 优先（WiFi 传输 200KB，0.5-0.8s/帧），命令执行后三路并行截图（立即线程+event唤醒+0.1s追截），前端双次刷新（250ms+650ms），端到端 ~0.65s；raw→JPEG 回退
- **三点菜单系统**: Header ☰ 按钮展开下拉菜单，含深色模式（localStorage 持久化、logo 自动切换、声纹白色）、调试面板（2s 刷新设备状态）、ASR 测试（Web Audio API 直采 PCM→降采样 16kHz→后端识别→置信度）、录音回放（最近 50 条列表播放）
- **连接按钮**: 点击 toggle 连接/断开，已连接时 hover 变红提示；断开自动停止镜像；页面加载自动同步后端连接状态，后端断连时前端同步变红
- **低置信度拒识 TTS**: 置信度 <0.4 拒识时异步播报"嗯？我没听清，能再说一遍吗？"
- **语音时长感知**: `_speech_duration()` 剔除首尾静音，"返回"+真实语音>0.6s 自动修正为"返回主页"
- **命令匹配精确优先**: `text == alias` 全等直接返回，避免"播放"被"播放音乐"截胡
- **Toast 通知系统**: 连接/断开/错误/停止录音等操作反馈以滑入动画 toast 展示（`toastIn`/`toastOut` keyframes），2.8s 自动消失，支持 success/error/info 三种类型 + SVG 图标
- **命令面板 (Ctrl+K)**: 搜索式快捷指令面板（`cmd-palette`），支持键盘导航（↑↓ Enter Esc），按设备/界面/工具分组，模糊过滤实时响应
- **侧边栏折叠**: 一键折叠至 64px 图标模式（`.sidebar.collapsed`），`localStorage` (`uu_sidebar_collapsed`) 持久化状态；折叠后隐藏文字标签/声纹可视化/PTT提示/状态徽章，按钮压缩为圆形图标，声纹 Canvas 通过 `!important` + 伪元素双重强制隐藏
- **消息右键菜单**: 气泡 `contextmenu` 事件弹出「复制文本」「重新发送」「删除」菜单，弹性动画（spring physics `cubic-bezier(0.34, 1.56, 0.64, 1)`）；删除带渐隐缩放动画，删除后保留欢迎消息
- **聊天区右键清空**: 聊天背景 `contextmenu` 事件弹出「清空聊天记录」，一键清除所有消息（保留欢迎消息）并 Toast 提示
- **指令列表最小化**: 可用指令弹窗新增最小化按钮（短横线图标），点击后弹窗收起为右上角浮动面板（`.help-mini`），仅显示分类 + 指令名称（无别名），支持展开恢复完整弹窗或关闭
- **时间戳悬停显示**: `.msg-time` 默认 `opacity: 0`，`msg-row:hover` 时渐显，减少视觉噪音
- **新消息滚动指示器**: 用户浏览历史消息时（`_scrolledUp` 标志），新 bot 消息触发底部浮动"新消息"按钮（`bounceDown` 动画），点击 `scrollToBottom()` 并清除标记
- **连接按钮加载旋转**: 连接/断开操作时 CSS `@keyframes spin` spinner 替代按钮文字，`disabled=true` 防重复点击
- **粒子背景性能优化**: `requestAnimationFrame` 30fps 节流（`FRAME_INTERVAL = 1000/30`）+ `visibilitychange` 事件页面不可见时暂停渲染（`_particlesPaused`），降低 CPU 占用
- **SVG 图标系统**: 全部 emoji（🎤⏹☀️📱🌙📊🎯📝）替换为内联 SVG 矢量图标，深色模式通过 `currentColor` 自动适配
- **消息头像悬停**: `msg-avatar` hover 时 `scale(1.2)` + `transition: transform 0.25s`，微交互增强
- **打字指示器**: 机器人回复前显示三点跳动 CSS 动画（`typingDot` keyframe），模拟思考状态，响应后自动移除
- **弹窗弹性动画**: 模态框/菜单弹出使用 `cubic-bezier(0.34, 1.56, 0.64, 1)` 弹性缓动，取代线性过渡
- **无障碍键盘导航**: 全面 ARIA 标签（`aria-label`/`role`）+ 键盘操作支持（Esc 关闭弹窗/面板、Tab 切换焦点、Enter 确认）
- **录音左滑删除**: 移动端 touch swipe 手势，`touchstart`/`touchmove`/`touchend` 实现录音列表项左滑露出删除按钮

### ⚠️ 已知限制

- **相近指令混淆**: "关闭护眼模式"/"关闭蓝牙"等共享前缀的指令仍有混淆概率，需更多训练数据
- **"返回主页"声学混淆**: 训练集中"打开XX"类指令有9条vs"返回主页"仅1条，模型有偏置；已通过语音时长感知+低置信拒识兜底
- **唤醒词已训练**: 你好优优、嘿优优已纳入 36 类训练，可正常识别但当前跳过唤醒校验（`SKIP_WAKE=True`）
- **CosyVoice 实时推理**: CosyVoice-300M 在 RTX 4050 笔记本 GPU 上 RTF=5~9，无法实时；但 95 条反馈短语已全部预合成为离线 WAV（PCM 16-bit），运行时 winsound 直读 <1ms；仅聊天对话等动态文本回退 edge-tts

## 🛠️ 技术方案

### ASR — Conformer-CTC（自训练）

| 项目 | 参数 |
|------|------|
| 架构 | Conformer Encoder + CTC Decoder |
| 层数 | 8 层 Conformer |
| 注意力头 | 4 |
| FFN 维度 | 512 |
| 输入 | 80 维 Mel 频谱 |
| 输出 | 字符级 CTC（~50 类） |
| 训练数据 | 7000 条（1000 原始 + 6000 增强） |
| 训练设备 | NVIDIA RTX 4050 6GB |

### TTS — CosyVoice 离线 WAV + edge-tts 动态兜底

- 引擎：CosyVoice-300M-SFT（离线 WAV 预合成）+ edge-tts（动态文本兜底）
- 音色：中文女（CosyVoice 预设）/ zh-CN-XiaoxiaoNeural（edge-tts）
- 方案：
  - ① **WAV 缓存直读**：95 条 CosyVoice 预合成 WAV（PCM 16-bit），覆盖全部指令反馈 + 唤醒回应 + 拒识提示，winsound 直读 <1ms
  - ② **edge-tts 动态合成**：仅聊天对话等未缓存文本，网络 ~2s
  - ③ **CosyVoice GPU 兜底**：断网时 fp16 GPU 合成（~60s，供极端情况）
- 覆盖率：指令反馈 100% 命中 WAV 缓存，日常使用无需 edge-tts
- ⚠️ CosyVoice-300M GPU 实时推理 RTF>5 仅限离线预合成，不用于运行时

### 语音唤醒

- 唤醒词：优优、你好优优、嘿优优
- 随机回应：6 句备选（"在！"、"你好，有何吩咐？" 等）
- 唤醒后 8 秒内免再次唤醒

### 命令匹配

- 36 条指令，180+ 别名话术
- 精确子串匹配 + 编辑距离模糊匹配（归一化编辑距离 < 0.4）
- 数值指令支持（"音量调到 50"、"亮度 80"）

### 智能开关

- 蓝牙：`settings get global bluetooth_on` 状态检测
- 夜间模式：`settings get secure ui_night_mode`（Samsung 反值适配）
- 护眼模式：`settings get system blue_light_filter`
- 方向性控制：检测当前状态，"打开"已开不操作，"关闭"已关不操作

## 🎯 操作说明

| 模式 | 唤醒词 | 触发方式 |
|------|--------|---------
| 文字输入 | 不需要 | 输入框输入指令，回车发送 |
| 语音控制 | 可选 | **按住键盘 V 键说话，松手即识别执行**；Esc 键取消 |

### 支持指令（36 条）

| 分类 | 指令 |
|------|------|
| 基础 | 锁屏、亮屏、返回主页、返回、静音、取消静音 |
| 亮度/音量 | 调高亮度、调低亮度、调高音量、调低音量 |
| 方向开关 | 打开蓝牙、关闭蓝牙、蓝牙、打开护眼模式、关闭护眼模式、护眼模式、打开夜间模式、关闭夜间模式、夜间模式 |
| 应用 | 打开哔哩哔哩、打开QQ、打开酷狗、打开相机、打开设置、打开控制中心 |
| 滑动 | 上滑、下滑、左滑、右滑 |
| 媒体 | 播放、暂停、下一首、上一首 |
| 相机 | 拍照 |
| 唤醒 | 你好优优、嘿优优 |




