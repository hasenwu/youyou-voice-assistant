import tkinter as tk
from tkinter import ttk, messagebox
import os

from adb_executor import get_executor, get_config


class VoiceControlPanel:
    def __init__(self, root):
        self.root = root
        self.root.title("《数字语音处理》期末项目 - 智能语音中控")
        self.root.geometry("700x800")
        self.root.minsize(600, 600)

        # 统一执行器
        self.executor = get_executor()
        self.cfg = get_config()

        # --- 核心布局：创建画布和滚动条 ---
        self.main_canvas = tk.Canvas(root)
        scrollbar = ttk.Scrollbar(root, orient="vertical", command=self.main_canvas.yview)
        self.scrollable_frame = ttk.Frame(self.main_canvas)
        self.scrollable_frame.bind(
            "<Configure>",
            lambda e: self.main_canvas.configure(scrollregion=self.main_canvas.bbox("all"))
        )
        self.main_canvas.create_window((0, 0), window=self.scrollable_frame, anchor="nw")
        self.main_canvas.configure(yscrollcommand=scrollbar.set)
        self.main_canvas.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")
        self.root.bind("<MouseWheel>", lambda e: self.main_canvas.yview_scroll(int(-1 * (e.delta / 120)), "units"))

        self.build_ui(self.scrollable_frame)

    def build_ui(self, container):
        style = ttk.Style()
        style.configure('TButton', font=('微软雅黑', 10), padding=6)
        style.configure('H1.TButton', font=('微软雅黑', 11, 'bold'), foreground='blue')

        # --- 1. 顶部连接区 ---
        connect_frame = ttk.LabelFrame(container, text="📡 设备连接状态", padding=10)
        connect_frame.pack(padx=20, pady=10, fill="x")
        ttk.Label(connect_frame, text="设备IP:").grid(row=0, column=0, padx=5)
        self.ip_entry = ttk.Entry(connect_frame, width=15)
        self.ip_entry.insert(0, self.cfg.get("device", {}).get("default_ip", "172.20.10.3"))
        self.ip_entry.grid(row=0, column=1, padx=5)
        self.connect_btn = ttk.Button(connect_frame, text="连接设备", command=self.connect_device, style='H1.TButton')
        self.connect_btn.grid(row=0, column=2, padx=20)
        self.status_label = ttk.Label(connect_frame, text="未连接", foreground="red", font=('微软雅黑', 10, 'bold'))
        self.status_label.grid(row=0, column=3, padx=10)

        # --- 2. 基础控制区 ---
        ctrl_frame = ttk.LabelFrame(container, text="🎛️ 基础控制与调节", padding=10)
        ctrl_frame.pack(padx=20, pady=5, fill="x")

        # 第一行：功能键 (锁屏、主页、返回、静音)
        row1 = ttk.Frame(ctrl_frame)
        row1.pack(side="top", fill="x", pady=2)
        ttk.Button(row1, text="🔒 锁屏", command=lambda: self._run_action("lock_screen")).pack(side="left", padx=5)
        ttk.Button(row1, text="🏠 主页", command=lambda: self._run_action("go_home")).pack(side="left", padx=5)
        ttk.Button(row1, text="↩️ 返回", command=lambda: self._run_action("go_back")).pack(side="left", padx=5)
        ttk.Button(row1, text="🔇 静音", command=self.toggle_mute).pack(side="left", padx=5)

        # --- 新增：下拉控制中心按钮 ---
        ttk.Button(row1, text="🔽 下拉控制中心", command=lambda: self._run_action("open_control_center")).pack(
            side="left", padx=5)

        # 第二行：亮度与音量调节
        row2 = ttk.Frame(ctrl_frame)
        row2.pack(side="top", fill="x", pady=2)
        # 亮度控制
        ttk.Button(row2, text="🔆 亮度+", command=self.brightness_up).pack(side="left", padx=5)
        ttk.Button(row2, text="🔅 亮度-", command=self.brightness_down).pack(side="left", padx=5)
        # 音量控制 (新增)
        ttk.Button(row2, text="🔊 音量+", command=lambda: self._run_action("volume_up")).pack(side="left", padx=5)
        ttk.Button(row2, text="🔉 音量-", command=lambda: self._run_action("volume_down")).pack(side="left", padx=5)

        # --- 修复：定义 row3 并加入滑动功能 ---
        row3 = ttk.Frame(ctrl_frame)
        row3.pack(side="top", fill="x", pady=2)
        ttk.Button(row3, text="⬅️ 左滑", command=lambda: self._run_action("swipe_left")).pack(
            side="left", padx=5)
        ttk.Button(row3, text="➡️ 右滑", command=lambda: self._run_action("swipe_right")).pack(
            side="left", padx=5)
        ttk.Button(row3, text="⬆️ 上滑", command=lambda: self._run_action("swipe_up")).pack(
            side="left", padx=5)
        ttk.Button(row3, text="⬇️ 下滑", command=lambda: self._run_action("swipe_down")).pack(
            side="left", padx=5)

        # --- 3. 智能 App 打开区 ---
        app_frame = ttk.LabelFrame(container, text="🚀 智能打开 App (底层包名启动)", padding=10)
        app_frame.pack(padx=20, pady=5, fill="x")
        ttk.Label(app_frame, text="输入名称(如B站):").pack(side="left", padx=5)
        self.app_input = ttk.Entry(app_frame, width=20)
        self.app_input.insert(0, "B站")
        self.app_input.pack(side="left", padx=5)
        ttk.Button(app_frame, text="执行打开", command=self.smart_open_app).pack(side="left", padx=5)

        # --- 4. 新增：快捷开关区 (蓝牙、护眼、夜间模式) ---
        quick_frame = ttk.LabelFrame(container, text="⚡ 三模快捷开关 (坐标精准版)", padding=10)
        quick_frame.pack(padx=20, pady=5, fill="x")

        # 按钮布局
        ttk.Button(quick_frame, text="Bluetooth 蓝牙", command=self.toggle_bluetooth).pack(side="left", padx=10)
        ttk.Button(quick_frame, text="👓 护眼模式", command=self.toggle_eye_care).pack(side="left", padx=10)
        ttk.Button(quick_frame, text="🌙 夜间模式", command=self.toggle_night_mode).pack(side="left", padx=10)

        # --- 5. 结果显示区 ---
        result_frame = ttk.LabelFrame(container, text="📝 执行结果日志", padding=10)
        result_frame.pack(padx=20, pady=10, fill="both", expand=True)
        self.result_text = tk.Text(result_frame, height=10, state='disabled', font=('Consolas', 10))
        scrollbar_res = ttk.Scrollbar(result_frame, command=self.result_text.yview)
        self.result_text.configure(yscrollcommand=scrollbar_res.set)
        self.result_text.pack(side="left", fill="both", expand=True)
        scrollbar_res.pack(side="right", fill="y")

    # --- 核心辅助函数 ---

    def _run_action(self, action_id, value=None, alias=""):
        """通过统一执行层执行指令并显示结果"""
        if not self.check_connection(): return
        feedback = self.executor.execute(action_id, value=value, alias=alias)
        self.display_result(f"✅ {feedback}")
        return feedback

    def ensure_control_center_open(self, callback):
        """确保控制中心已打开，然后执行回调函数"""
        self.display_result("🔽 正在确保控制中心已展开...")
        self.executor.execute("open_control_center")
        self.root.after(1000, callback)

    # --- 开关功能实现 ---

    def toggle_bluetooth(self):
        if not self.check_connection(): return
        def action():
            feedback = self.executor.execute("toggle_bluetooth")
            self.display_result(f"✅ {feedback}")
        self.ensure_control_center_open(action)

    def toggle_eye_care(self):
        if not self.check_connection(): return
        def action():
            feedback = self.executor.execute("toggle_eye_care")
            self.display_result(f"✅ {feedback}")
        self.ensure_control_center_open(action)

    def toggle_night_mode(self):
        if not self.check_connection(): return
        def action():
            self.display_result("⬅️ 正在切换至夜间模式面板...")
            feedback = self.executor.execute("toggle_night_mode")
            self.display_result(f"✅ {feedback}")
        self.ensure_control_center_open(action)

    # --- 原有功能函数 (保持不变) ---

    def connect_device(self):
        ip = self.ip_entry.get().strip()
        self.display_result(f"🔄 正在连接 {ip} ...")
        ok, msg = self.executor.connect(ip)
        if ok:
            self.status_label.config(text=f"已连接: {ip}", foreground="green")
            self.display_result(f"✅ {msg}")
            self.executor.start_auto_reconnect()
        else:
            self.status_label.config(text="连接失败", foreground="red")
            self.display_result(f"❌ {msg}")

    def check_connection(self):
        if self.status_label.cget("text") == "未连接":
            messagebox.showwarning("警告", "请先连接设备！")
            return False
        return True

    def display_result(self, text):
        self.result_text.config(state='normal')
        self.result_text.insert('end', text + '\n' + '-' * 50 + '\n')
        self.result_text.see('end')
        self.result_text.config(state='disabled')

    def brightness_up(self):
        if not self.check_connection(): return
        feedback = self.executor.execute("brightness_up")
        self.display_result(f"🔆 {feedback}")

    def brightness_down(self):
        if not self.check_connection(): return
        feedback = self.executor.execute("brightness_down")
        self.display_result(f"🔅 {feedback}")

    def smart_open_app(self):
        if not self.check_connection(): return
        app_name = self.app_input.get().strip()
        feedback = self.executor.open_app_by_name(app_name)
        if "未找到" in feedback:
            self.display_result(f"❌ {feedback}，请在 config.json 中添加包名。")
        else:
            self.display_result(f"🚀 {feedback}")

    def toggle_mute(self):
        if not self.check_connection(): return
        self._run_action("mute")

    # ── 新增：语音指令调用的公开方法 ──

    def open_app_by_name(self, name):
        """按名称打开App（供语音指令调用）"""
        if not self.check_connection():
            return
        feedback = self.executor.open_app_by_name(name)
        self.display_result(f"🚀 {feedback}")

    def media_play_pause(self):
        if not self.check_connection(): return
        self._run_action("media_play_pause")

    def media_next(self):
        if not self.check_connection(): return
        self.executor.execute("media_next")
        self.display_result("⏭️ 下一首")

    def media_previous(self):
        if not self.check_connection(): return
        self.executor.execute("media_previous")
        self.display_result("⏮️ 上一首")

    def camera_capture(self):
        if not self.check_connection(): return
        self.executor.execute("camera_shoot")
        self.display_result("📸 拍照完成")

    def unmute(self):
        if not self.check_connection(): return
        self.executor.execute("unmute")
        self.display_result("🔊 声音已恢复")

    def do_swipe(self, direction):
        """执行滑动操作：up/down/left/right"""
        if not self.check_connection():
            return
        direction_map = {"up": "swipe_up", "down": "swipe_down", "left": "swipe_left", "right": "swipe_right"}
        action_id = direction_map.get(direction)
        if action_id:
            self.executor.execute(action_id)
            self.display_result(f"✅ {direction}滑完成")

    def set_brightness(self, value):
        if not self.check_connection(): return
        feedback = self.executor.execute("brightness_set", value=value)
        self.display_result(f"🔆 {feedback}")

    def set_volume(self, value):
        if not self.check_connection(): return
        feedback = self.executor.execute("volume_set", value=value)
        self.display_result(f"🔊 {feedback}")

    def voice_execute(self, action_id, value=None, alias=""):
        """
        根据command_mapper返回的action_id执行对应操作。
        供 main_controller 调用。委托给统一执行层。
        返回: 执行结果的描述文本（用于TTS播报）
        """
        if not self.check_connection():
            return None
        return self.executor.execute(action_id, value=value, alias=alias)


if __name__ == "__main__":
    root = tk.Tk()
    app = VoiceControlPanel(root)
    root.mainloop()