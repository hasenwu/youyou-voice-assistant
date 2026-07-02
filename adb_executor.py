"""
统一 ADB 执行层：所有 UI（Tkinter / Chat / Web）共享同一套指令执行逻辑。
职责：
  ① ADB 连接管理（连接 / 断开 / 自动重连）
  ② 设备状态查询（蓝牙 / 护眼 / 夜间 / 屏幕亮灭）
  ③ 指令执行（keyevent / 亮度 / 音量 / 开关 / App / 滑动）
  ④ 智能开关（状态感知 + 方向性意图推断）
配置：从 config.json 读取坐标、包名、阈值等硬编码参数。
"""
import json
import os
import re
import subprocess
import threading
import time
import logging

logger = logging.getLogger(__name__)

# ── 配置加载 ──
_CONFIG_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "config.json")


def _load_config():
    """加载并缓存 config.json"""
    global _config_cache
    try:
        with open(_CONFIG_PATH, "r", encoding="utf-8") as f:
            _config_cache = json.load(f)
    except Exception as e:
        logger.error(f"加载 config.json 失败: {e}，使用空配置")
        _config_cache = {}
    return _config_cache


_config_cache = None
_config_lock = threading.Lock()


def get_config():
    """线程安全的配置获取"""
    global _config_cache
    if _config_cache is None:
        with _config_lock:
            if _config_cache is None:
                _load_config()
    return _config_cache


def reload_config():
    """运行时热重载配置"""
    return _load_config()


# ══════════════════════════════════════════════
#  AdbExecutor — 核心执行器
# ══════════════════════════════════════════════
class AdbExecutor:
    """
    统一的 ADB 指令执行器。
    线程安全：所有 ADB 调用通过内部锁串行化，避免并发冲突。
    """

    def __init__(self):
        self._lock = threading.RLock()  # RLock：支持嵌套锁，_smart_toggle 内部调用 _adb 时不deadlock
        self._connected = False
        self._device_ip = ""
        self._reconnect_thread = None
        self._reconnect_stop = threading.Event()

    # ── 连接管理 ──

    @property
    def connected(self):
        return self._connected

    def connect(self, ip=None):
        """
        连接 ADB 设备。
        Args:
            ip: 设备 IP，为空则使用 config.json 默认值
        Returns:
            (success: bool, message: str)
        """
        cfg = get_config()
        if ip is None:
            ip = cfg.get("device", {}).get("default_ip", "172.20.10.3")
        port = cfg.get("device", {}).get("adb_port", 5555)
        timeout = cfg.get("device", {}).get("adb_timeout", 10)

        with self._lock:
            self._device_ip = ip
            try:
                r = subprocess.run(
                    f"adb connect {ip}:{port}",
                    shell=True, capture_output=True, text=True,
                    timeout=timeout, encoding="utf-8", errors="replace"
                )
                if "connected" in r.stdout or "already connected" in r.stdout:
                    self._connected = True
                    self._reconnect_stop.clear()
                    return True, f"已连接到 {ip}"
                else:
                    self._connected = False
                    return False, "连接失败"
            except Exception as e:
                self._connected = False
                return False, f"连接异常: {e}"

    def disconnect(self):
        """断开 ADB 连接"""
        self._reconnect_stop.set()
        with self._lock:
            try:
                subprocess.run("adb disconnect", shell=True, capture_output=True, timeout=5)
            except Exception:
                pass
            self._connected = False
        return "已断开连接"

    def start_auto_reconnect(self):
        """启动后台自动重连守护线程"""
        if self._reconnect_thread and self._reconnect_thread.is_alive():
            return
        self._reconnect_stop.clear()
        self._reconnect_thread = threading.Thread(target=self._reconnect_loop, daemon=True)
        self._reconnect_thread.start()
        logger.info("自动重连守护已启动")

    def stop_auto_reconnect(self):
        self._reconnect_stop.set()

    def _reconnect_loop(self):
        while not self._reconnect_stop.is_set():
            cfg = get_config()
            interval = cfg.get("device", {}).get("reconnect_interval", 30)
            self._reconnect_stop.wait(interval)
            if self._reconnect_stop.is_set():
                break
            if not self._connected or not self._device_ip:
                continue
            max_retries = cfg.get("device", {}).get("reconnect_max_retries", 3)
            # 检测连接是否还在
            try:
                r = subprocess.run("adb devices", shell=True, capture_output=True,
                                   text=True, timeout=5, encoding="utf-8", errors="replace")
                if "device" not in r.stdout or "unauthorized" in r.stdout:
                    logger.warning("设备断连，尝试重连...")
                    for attempt in range(max_retries):
                        ok, msg = self.connect(self._device_ip)
                        if ok:
                            logger.info(f"重连成功 ({attempt + 1}/{max_retries})")
                            break
                        self._reconnect_stop.wait(5)
                        if self._reconnect_stop.is_set():
                            return
                    else:
                        logger.error(f"重连失败 ({max_retries} 次)")
            except Exception as e:
                logger.error(f"重连检测异常: {e}")

    # ── ADB 底层 ──

    def _adb(self, cmd, timeout=5):
        """执行单条 ADB shell 命令，返回 stdout"""
        with self._lock:
            try:
                r = subprocess.run(
                    f"adb shell {cmd}", shell=True,
                    capture_output=True, text=True, timeout=timeout,
                    encoding="utf-8", errors="replace"
                )
                return r.stdout.strip()
            except Exception as e:
                logger.error(f"ADB 命令失败 [{cmd}]: {e}")
                return ""

    # ── 设备状态查询 ──

    def get_bluetooth_state(self):
        """返回 'on' / 'off' / 'unknown'"""
        try:
            val = self._adb("settings get global bluetooth_on")
            if val == "1":
                return "on"
            if val == "0":
                return "off"
        except Exception:
            pass
        try:
            dump = self._adb("dumpsys bluetooth_manager")
            if any(s in dump for s in ["mState=ON", "mState: ON", "state: ON"]):
                return "on"
            if any(s in dump for s in ["mState=OFF", "mState: OFF", "state: OFF"]):
                return "off"
        except Exception:
            pass
        return "unknown"

    def get_night_mode_state(self):
        """返回 'on' / 'off' / 'unknown'（Samsung: 2=暗色开, 1=亮色关）"""
        try:
            val = self._adb("settings get secure ui_night_mode")
            if val == "2":
                return "on"
            if val == "1":
                return "off"
        except Exception:
            pass
        try:
            r = self._adb("cmd uimode night")
            if "yes" in r:
                return "on"
            if "no" in r:
                return "off"
        except Exception:
            pass
        return "unknown"

    def get_eye_care_state(self):
        """返回 'on' / 'off' / 'unknown'"""
        for key in ["blue_light_filter", "eye_comfort", "reading_mode",
                     "blue_light_filter_night", "blue_light"]:
            try:
                val = self._adb(f"settings get system {key}")
                if val == "1":
                    return "on"
                if val == "0":
                    return "off"
            except Exception:
                continue
        return "unknown"

    def get_screen_state(self):
        """返回 'on' / 'off' / 'unknown'"""
        try:
            dump = self._adb("dumpsys power")
            if "mWakefulness=Asleep" in dump:
                return "off"
            if "mWakefulness=Awake" in dump:
                return "on"
        except Exception:
            pass
        try:
            dump = self._adb("dumpsys display")
            if "mScreenState=OFF" in dump:
                return "off"
            if "mScreenState=ON" in dump:
                return "on"
        except Exception:
            pass
        return "unknown"

    def get_screen_orientation(self):
        """返回 '横屏' / '竖屏'"""
        try:
            result = self._adb("wm size")
            m = re.search(r'(\d+)x(\d+)', result)
            if m:
                return "横屏" if int(m.group(1)) > int(m.group(2)) else "竖屏"
        except Exception:
            pass
        return "竖屏"

    def get_mute_state(self):
        """返回 'muted' / 'unmuted' / 'unknown'
        通过音乐流音量判断：音量为0 = muted，否则 = unmuted"""
        try:
            # 先尝试 get-stream-volume（Android 11+）
            val = self._adb("cmd audio get-stream-volume 3")
            if val.isdigit():
                return "muted" if int(val) == 0 else "unmuted"
        except Exception:
            pass
        try:
            # 回退：解析 dumpsys audio
            dump = self._adb("dumpsys audio", timeout=8)
            for line in dump.splitlines():
                if "Stream Music" in line or "STREAM_MUSIC" in line:
                    if "volume: 0" in line or "volume=0" in line:
                        return "muted"
                    if "volume:" in line or "volume=" in line:
                        return "unmuted"
                # Samsung 特有：mMute
                if "mMute" in line and "true" in line:
                    return "muted"
                if "mMute" in line and "false" in line:
                    return "unmuted"
        except Exception:
            pass
        return "unknown"

    # ── 智能开关（状态感知 + 方向性意图） ──

    @staticmethod
    def _parse_toggle_intent(alias):
        """从别名文本推断操作意图：'on' / 'off' / 'toggle'"""
        alias = alias.lower() if alias else ""
        if any(w in alias for w in ["打开", "开启", "启动", "open", "on", "开"]):
            return "on"
        if any(w in alias for w in ["关闭", "关掉", "关", "close", "off", "停用"]):
            return "off"
        return "toggle"

    def _smart_toggle(self, action_id, alias=""):
        """
        智能开关：检测当前状态 → 根据意图决定是否切换。
        整个序列（状态查询 + 下拉控制中心 + 点击坐标）在同一把锁内完成，
        保证原子性，防止其他线程插入 ADB 指令破坏 UI 状态。
        返回反馈文本。
        """
        with self._lock:
            return self._smart_toggle_inner(action_id, alias)

    def _smart_toggle_inner(self, action_id, alias=""):
        """智能开关内部实现（调用方需已持有 self._lock）"""
        cfg = get_config()
        toggle_map = cfg.get("toggle_mapping", {})
        icon_coords = cfg.get("icon_coords", {})
        night_swipe = cfg.get("night_mode_swipe", "")

        target = toggle_map.get(action_id, "未知")
        intent = self._parse_toggle_intent(alias)

        # 1. 获取当前状态
        bt_actions = ("toggle_bluetooth", "open_bluetooth", "close_bluetooth")
        nm_actions = ("toggle_night_mode", "open_night_mode", "close_night_mode")
        ec_actions = ("toggle_eye_care", "open_eye_care", "close_eye_care")

        if action_id in bt_actions:
            current = self.get_bluetooth_state()
        elif action_id in nm_actions:
            current = self.get_night_mode_state()
        elif action_id in ec_actions:
            current = self.get_eye_care_state()
        else:
            current = "unknown"

        # 2. 状态匹配：避免无效操作
        if intent == "on" and current == "on":
            return f"{target}已经是打开状态"
        if intent == "off" and current == "off":
            return f"{target}已经是关闭状态"
        if current == "unknown" and intent in ("on", "off"):
            return f"无法检测{target}当前状态，请直接说「{target}」切换"

        # 3. 执行切换：下拉控制中心 → 等待动画 → 点击坐标
        self._adb("cmd statusbar expand-settings")
        time.sleep(1.2)

        orient = self.get_screen_orientation()
        coords = icon_coords.get(target, {})
        xy = coords.get(orient)
        if not xy:
            return f"{target}坐标未配置 ({orient})"

        x, y = xy

        # 夜间模式需要额外左滑切换面板页
        if action_id in nm_actions and night_swipe:
            self._adb(night_swipe)
            time.sleep(0.5)

        self._adb(f"input tap {x} {y}")

        if intent == "toggle":
            return f"{target}已切换"
        elif intent == "on":
            return f"{target}已打开"
        else:
            return f"{target}已关闭"

    # ── 主执行入口 ──

    def execute(self, action_id, value=None, alias=""):
        """
        统一指令执行入口。所有 UI 调用此方法。
        Args:
            action_id: 指令动作 ID（如 'go_home', 'brightness_up'）
            value:     数值型指令的值（亮度/音量百分比）
            alias:     匹配到的别名文本（用于 toggle 方向推断）
        Returns:
            feedback: 执行结果文本（可直接用于 TTS 播报）
        """
        cfg = get_config()

        # ── 数值型指令 ──
        if action_id == "brightness_set" and value is not None:
            v = max(cfg.get("brightness_min", 0),
                    min(cfg.get("brightness_max", 255), int(value)))
            self._adb(f"settings put system screen_brightness {v}")
            return f"亮度已设置为 {v}"

        if action_id == "volume_set" and value is not None:
            v = max(0, min(cfg.get("volume_max_percent", 100), int(value)))
            max_dev = cfg.get("volume_max_device", 15)
            self._adb(f"media volume --show --stream 3 --set {int(v / 100 * max_dev)}")
            return f"音量已设置为 {v}%"

        # ── 亮度调节 ──
        if action_id == "brightness_up":
            step = cfg.get("brightness_step", 50)
            cur = self._adb("settings get system screen_brightness")
            if cur.isdigit():
                v = min(int(cur) + step, cfg.get("brightness_max", 255))
                self._adb(f"settings put system screen_brightness {v}")
                return "亮度已调高"
            return "亮度调节失败"

        if action_id == "brightness_down":
            step = cfg.get("brightness_step", 50)
            cur = self._adb("settings get system screen_brightness")
            if cur.isdigit():
                v = max(int(cur) - step, cfg.get("brightness_min", 0))
                self._adb(f"settings put system screen_brightness {v}")
                return "亮度已调低"
            return "亮度调节失败"

        # ── 锁屏/亮屏（状态感知） ──
        if action_id == "lock_screen":
            state = self.get_screen_state()
            if state == "off":
                return "屏幕已锁定"
            self._adb("input keyevent 26")
            return "屏幕已锁定"

        if action_id == "unlock_screen":
            state = self.get_screen_state()
            if state == "on":
                return "屏幕已点亮"
            self._adb("input keyevent 26")
            return "屏幕已点亮"

        # ── 静音/取消静音（状态感知） ──
        if action_id == "mute":
            state = self.get_mute_state()
            if state == "muted":
                return "当前已静音"
            self._adb("input keyevent 164")
            return "已静音"

        if action_id == "unmute":
            state = self.get_mute_state()
            if state == "unmuted":
                return "当前已非静音"
            self._adb("input keyevent 164")
            return "声音已恢复"

        # ── keyevent 映射 ──
        key_map = cfg.get("keyevent_mapping", {})
        if action_id in key_map:
            entry = key_map[action_id]
            self._adb(entry["cmd"])
            return entry["feedback"]

        # ── 智能开关 ──
        toggle_map = cfg.get("toggle_mapping", {})
        if action_id in toggle_map:
            return self._smart_toggle(action_id, alias)

        # ── App 启动 ──
        app_map = cfg.get("action_app_mapping", {})
        if action_id in app_map:
            entry = app_map[action_id]
            self._adb(f"monkey -p {entry['package']} 1")
            return f"已打开 {entry['name']}"

        return "指令已执行"

    def open_app_by_name(self, name):
        """按名称打开 App（供 UI 直接调用）"""
        name = name.strip().lower()
        app_map = get_config().get("app_mapping", {})
        pkg = app_map.get(name)
        if pkg:
            self._adb(f"monkey -p {pkg} 1")
            return f"已打开 {name}"
        return f"未找到 App: {name}"


# ── 全局单例 ──
_instance = None
_instance_lock = threading.Lock()


def get_executor():
    """获取全局 AdbExecutor 单例"""
    global _instance
    if _instance is None:
        with _instance_lock:
            if _instance is None:
                _instance = AdbExecutor()
    return _instance
