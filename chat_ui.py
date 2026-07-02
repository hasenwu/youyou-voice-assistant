"""
现代对话式智能语音中控 — 左侧导航 + 圆角气泡 + 磨砂风格 + 优优人格
运行方式：python chat_ui.py
"""
import tkinter as tk
from tkinter import ttk
import threading
import time
import random
import re
from datetime import datetime
from PIL import Image, ImageTk

from voice_listener import VoiceListener
from command_mapper import (
    COMMAND_ALIASES, WAKE_WORDS, WAKE_RESPONSES, TRAINING_LABELS,
    detect_wake_word, get_random_wake_response, match_command, match_numeric_command
)
from adb_executor import get_executor, get_config

# ══════════════════════════════════════════════
#  配色方案
# ══════════════════════════════════════════════
C = {
    "cyan1":   "#9FE7E7",   # (159,231,231)  浅青
    "cyan2":   "#6ECBD3",   # (110,203,211)  中青
    "blue1":   "#E8FBFF",   # (232,251,255)  极浅蓝
    "teal":    "#289FB7",   # (40,159,183)   青蓝
    "dark":    "#146B8C",   # (20,107,140)   深青
    "darkest": "#0F1A1B",   # (15,26,27)     近黑
    "white":   "#FFFFFF",
    "user_bubble": "#289FB7",
    "bot_bubble":  "#D5F5F5",
    "sidebar_bg":  "#0F1A1B",
}


# ══════════════════════════════════════════════
#  离线 / 对话 人格回复库
# ══════════════════════════════════════════════
NO_CONNECT_REPLIES = [
    "抱歉，请先连接设备哦～",
    "你不连设备是要我爬网线全互联网找吗！",
    "不连设备不 work～先点左上角的连接吧！",
]

CHAT_MAP = {
    "你好":   ["你好呀！", "嗨～有什么可以帮你的？", "嗨嗨！"],
    "谢谢":   ["不客气～", "这都是我应该做的！", "嘿嘿，客气啦"],
    "再见":   ["拜拜！", "再见哦～有需要再叫我！", "下次见！"],
    "你是谁": ["我是优优，你的智能语音助手～", "优优，一个爱唠嗑的语音中控！"],
    "你叫":   ["我叫优优！", "优优～你的专属智能助手"],
    "干什么": ["我能帮你控制平板！连上设备后可以开关蓝牙、调亮度、打开App～"],
    "你好美": ["哎呀谢谢！今天喝了润滑油吗这么会说话～"],
    "多大了": ["我诞生于2026年，刚满月！"],
    "聪明":   ["嘿嘿，都是开发者教得好～", "那当然，我师出名门！"],
    "傻":     ["😢 我会努力的！", "呜呜，给点面子嘛...说得我好伤心"],
    "笨蛋":   ["你才笨蛋！我可是过五关斩六将训练出来的！"],
    "智障":   ["你再说一遍？信不信我...继续微笑服务？"],
    "可爱":   ["嘿嘿，被你看出来了！", "谢谢！你也很可爱～"],
    "晚安":   ["晚安！做个好梦～", "休息吧，我在这儿守着！"],
    "早上好": ["早上好呀！今天也是元气满满的一天！", "早！"],
    "爱你":   ["😳 这...这多不好意思...", "你这么说我会当真的！"],
}

RANDOM_CHAT = [
    "嗯？我没太明白，你是想控制设备吗？去看看指令说明？",
    "有意思！不过我的主业是控制平板哈哈，要不要连上试试？",
    "这个不在我的知识库里诶～不过连上设备我可以帮你调音量！",
    "哈哈，你说得对！不过现在咱先连上设备？",
]


# ══════════════════════════════════════════════
#  工具：Canvas 圆角矩形
# ══════════════════════════════════════════════
def _draw_round_rect(canvas, x1, y1, x2, y2, r=18, **kwargs):
    """在 Canvas 上绘制圆角矩形，返回所有图元 ID 列表"""
    ids = []
    ids.append(canvas.create_arc(x1, y1, x1+2*r, y1+2*r, start=90, extent=90,
                                  style="pieslice", outline="", **kwargs))
    ids.append(canvas.create_arc(x2-2*r, y1, x2, y1+2*r, start=0, extent=90,
                                  style="pieslice", outline="", **kwargs))
    ids.append(canvas.create_arc(x1, y2-2*r, x1+2*r, y2, start=180, extent=90,
                                  style="pieslice", outline="", **kwargs))
    ids.append(canvas.create_arc(x2-2*r, y2-2*r, x2, y2, start=270, extent=90,
                                  style="pieslice", outline="", **kwargs))
    ids.append(canvas.create_rectangle(x1+r, y1, x2-r, y2,
                outline="", **kwargs))
    ids.append(canvas.create_rectangle(x1, y1+r, x2, y2-r,
                outline="", **kwargs))
    return ids


class ChatUI:
    """现代对话式中控"""

    def __init__(self):
        self.root = tk.Tk()
        self.root.title("优优 · 智能语音中控")
        self.root.geometry("980x680")
        self.root.minsize(780, 500)
        self.root.configure(bg=C["darkest"])
        self.root.attributes("-alpha", 0.98)

        # ── 状态 ──
        self._connected = False
        self.executor = get_executor()
        self.cfg = get_config()
        self.device_ip = tk.StringVar(value=self.cfg.get("device", {}).get("default_ip", "172.20.10.3"))
        self._asr_model = None
        self.listener = None
        self._active = False
        self._processing = False
        self._last_wake_time = 0
        self._wake_window = self.cfg.get("wake_window_seconds", 8)

        # ── 加载图片 ──
        self._load_images()

        # ── 构建 UI ──
        self._build_sidebar()
        self._build_main_area()
        self._build_input_bar()

        # ── 欢迎 ──
        self._add_bot_message("你好！我是优优，你的智能语音中控～\n先点击左上角连接设备，就可以语音或文字控制平板啦！")

        # ── 轮询 ──
        self._poll()

    # ════════════════════════════════════════
    #  图片加载
    # ════════════════════════════════════════
    def _load_images(self):
        try:
            logo_img = Image.open("icon_youyou_logo.png").resize((48, 48), Image.LANCZOS)
            self.logo_photo = ImageTk.PhotoImage(logo_img)

            avatar_img = Image.open("icon_youyou_image.jpg").resize((80, 80), Image.LANCZOS)
            self.avatar_photo = ImageTk.PhotoImage(avatar_img)

            bubble_img = Image.open("icon_youyou_image.jpg").resize((30, 30), Image.LANCZOS)
            self.bubble_photo = ImageTk.PhotoImage(bubble_img)
        except Exception:
            self.logo_photo = None
            self.avatar_photo = None
            self.bubble_photo = None

    # ════════════════════════════════════════
    #  左侧导航栏
    # ════════════════════════════════════════
    def _build_sidebar(self):
        sidebar = tk.Frame(self.root, bg=C["sidebar_bg"], width=220)
        sidebar.pack(side="left", fill="y")
        sidebar.pack_propagate(False)

        # Logo
        logo_frame = tk.Frame(sidebar, bg=C["sidebar_bg"])
        logo_frame.pack(pady=(20, 10))
        if self.logo_photo:
            tk.Label(logo_frame, image=self.logo_photo, bg=C["sidebar_bg"]).pack()
        tk.Label(logo_frame, text="优优", font=("微软雅黑", 16, "bold"),
                 fg=C["cyan1"], bg=C["sidebar_bg"]).pack()
        tk.Label(logo_frame, text="智能语音中控", font=("微软雅黑", 9),
                 fg=C["cyan2"], bg=C["sidebar_bg"]).pack()

        # 分隔线
        ttk.Separator(sidebar, orient="horizontal").pack(fill="x", padx=20, pady=10)

        # 设备连接区
        conn_section = tk.Frame(sidebar, bg=C["sidebar_bg"])
        conn_section.pack(fill="x", padx=16, pady=8)
        tk.Label(conn_section, text="📡 设备连接", font=("微软雅黑", 11, "bold"),
                 fg="white", bg=C["sidebar_bg"], anchor="w").pack(fill="x")

        self.ip_entry = tk.Entry(conn_section, textvariable=self.device_ip,
                                  font=("微软雅黑", 10), relief="flat",
                                  bg=C["dark"], fg="white", insertbackground="white")
        self.ip_entry.pack(fill="x", pady=4, ipady=3)

        self.conn_btn = tk.Button(conn_section, text="连接设备",
                                   font=("微软雅黑", 10, "bold"),
                                   bg=C["teal"], fg="white", relief="flat",
                                   activebackground=C["cyan2"],
                                   cursor="hand2", command=self._connect_device)
        self.conn_btn.pack(fill="x", pady=2, ipady=4)

        self.conn_status = tk.Label(conn_section, text="○ 未连接",
                                     font=("微软雅黑", 9), fg="#e74c3c",
                                     bg=C["sidebar_bg"], anchor="w")
        self.conn_status.pack(fill="x", pady=(2, 0))

        # 分隔线
        ttk.Separator(sidebar, orient="horizontal").pack(fill="x", padx=20, pady=10)

        # 语音控制区
        voice_section = tk.Frame(sidebar, bg=C["sidebar_bg"])
        voice_section.pack(fill="x", padx=16, pady=8)
        tk.Label(voice_section, text="🎤 语音控制", font=("微软雅黑", 11, "bold"),
                 fg="white", bg=C["sidebar_bg"], anchor="w").pack(fill="x")

        self.voice_btn = tk.Button(voice_section, text="开启语音监听",
                                    font=("微软雅黑", 10),
                                    bg="#8e44ad", fg="white", relief="flat",
                                    activebackground="#9b59b6",
                                    cursor="hand2", command=self._toggle_voice)
        self.voice_btn.pack(fill="x", pady=4, ipady=4)

        self.voice_status = tk.Label(voice_section, text="● 未启用",
                                      font=("微软雅黑", 9), fg="#95a5a6",
                                      bg=C["sidebar_bg"], anchor="w")
        self.voice_status.pack(fill="x")

        # 指令说明按钮
        ttk.Separator(sidebar, orient="horizontal").pack(fill="x", padx=20, pady=10)
        tk.Button(sidebar, text="📋 指令说明", font=("微软雅黑", 10),
                  bg=C["dark"], fg="white", relief="flat",
                  activebackground=C["teal"],
                  cursor="hand2", command=self._show_help).pack(fill="x", padx=16, ipady=5)

        # 底部头像
        bottom_frame = tk.Frame(sidebar, bg=C["sidebar_bg"])
        bottom_frame.pack(side="bottom", pady=16)
        if self.avatar_photo:
            tk.Label(bottom_frame, image=self.avatar_photo, bg=C["sidebar_bg"]).pack()
        tk.Label(bottom_frame, text="优优 · UU", font=("微软雅黑", 9),
                 fg=C["cyan2"], bg=C["sidebar_bg"]).pack()

    # ════════════════════════════════════════
    #  主区域 — Canvas 聊天区
    # ════════════════════════════════════════
    def _build_main_area(self):
        main = tk.Frame(self.root, bg=C["blue1"])
        main.pack(side="left", fill="both", expand=True)

        # 顶部标题条
        title_bar = tk.Frame(main, bg=C["dark"], height=40)
        title_bar.pack(fill="x")
        title_bar.pack_propagate(False)
        tk.Label(title_bar, text="  💬 对话", font=("微软雅黑", 10, "bold"),
                 fg="white", bg=C["dark"]).pack(side="left", padx=12, pady=8)

        # Canvas 聊天区
        self._msg_canvas = tk.Canvas(main, bg=C["blue1"], highlightthickness=0)
        self._msg_canvas.pack(side="left", fill="both", expand=True)

        scrollbar = tk.Scrollbar(main, command=self._msg_canvas.yview)
        scrollbar.pack(side="right", fill="y")
        self._msg_canvas.configure(yscrollcommand=scrollbar.set)

        # 内层 Frame 承载消息
        self._msg_frame = tk.Frame(self._msg_canvas, bg=C["blue1"])
        self._msg_window = self._msg_canvas.create_window(
            (0, 0), window=self._msg_frame, anchor="nw", width=720
        )

        self._msg_frame.bind("<Configure>", self._on_msg_frame_configure)
        self._msg_canvas.bind("<Configure>", self._on_canvas_configure)
        self.root.bind("<MouseWheel>", self._on_mousewheel)
        self._msg_canvas.bind("<MouseWheel>", self._on_mousewheel)

        self._bubble_width = 680
        self._msg_count = 0

    def _on_msg_frame_configure(self, event):
        self._msg_canvas.configure(scrollregion=self._msg_canvas.bbox("all"))

    def _on_canvas_configure(self, event):
        self._msg_canvas.itemconfig(self._msg_window, width=event.width - 4)
        self._bubble_width = max(200, event.width - 100)

    def _on_mousewheel(self, event):
        self._msg_canvas.yview_scroll(int(-1 * event.delta / 120), "units")

    # ════════════════════════════════════════
    #  底部输入栏
    # ════════════════════════════════════════
    def _build_input_bar(self):
        bar = tk.Frame(self.root, bg=C["dark"], height=54)
        bar.pack(side="bottom", fill="x")
        bar.pack_propagate(False)

        self.input_entry = tk.Entry(bar, font=("微软雅黑", 11), relief="flat",
                                     bg="#1a3035", fg="white",
                                     insertbackground="white")
        self.input_entry.pack(side="left", fill="x", expand=True,
                               padx=(12, 6), pady=9, ipady=4)
        self.input_entry.bind("<Return>", lambda e: self._send_text())
        self.input_entry.insert(0, "输入指令或聊天...")
        self.input_entry.bind("<FocusIn>",
            lambda e: self.input_entry.delete(0, "end") if "输入指令" in self.input_entry.get() else None)

        tk.Button(bar, text="发 送", font=("微软雅黑", 10, "bold"),
                  bg=C["teal"], fg="white", relief="flat",
                  activebackground=C["cyan2"], cursor="hand2",
                  command=self._send_text).pack(side="left", padx=(0, 10),
                  ipadx=18, ipady=5)

    # ════════════════════════════════════════
    #  消息渲染
    # ════════════════════════════════════════
    def _add_user_message(self, text):
        """添加用户消息气泡（右侧青蓝色）"""
        container = tk.Frame(self._msg_frame, bg=C["blue1"])
        container.pack(fill="x", padx=10, pady=4)

        canvas = tk.Canvas(container, bg=C["blue1"], highlightthickness=0,
                           height=40)
        canvas.pack(side="right")

        ts = datetime.now().strftime("%H:%M")
        full_text = f"{text}\n  {ts}"

        # 测量文本
        lines = full_text.split("\n")
        max_chars = max(len(l) for l in lines)
        text_width = min(max_chars * 16 + 30, self._bubble_width - 60)
        line_count = 0
        for line in lines:
            line_count += max(1, -(-len(line) * 16 // (text_width - 20)))  # ceil division

        bubble_h = max(line_count * 22 + 24, 44)
        canvas.configure(height=bubble_h, width=text_width + 20)

        _draw_round_rect(canvas, 0, 2, text_width + 18, bubble_h - 2, r=14,
                          fill=C["user_bubble"])
        canvas.create_text(text_width // 2 + 8, bubble_h // 2,
                            text=full_text, fill="white",
                            font=("微软雅黑", 10), width=text_width - 20)
        self.root.after(50, self._scroll_bottom)

    def _add_bot_message(self, text):
        """添加优优消息气泡（左侧浅青色 + 头像）"""
        container = tk.Frame(self._msg_frame, bg=C["blue1"])
        container.pack(fill="x", padx=10, pady=4)

        # 头像
        if self.bubble_photo:
            avatar = tk.Label(container, image=self.bubble_photo, bg=C["blue1"])
            avatar.pack(side="left", padx=(4, 6), pady=(6, 0))
        else:
            tk.Label(container, text="🤖", font=("微软雅黑", 14),
                     bg=C["blue1"]).pack(side="left", padx=(4, 6), pady=(6, 0))

        canvas = tk.Canvas(container, bg=C["blue1"], highlightthickness=0,
                           height=40)
        canvas.pack(side="left")

        ts = datetime.now().strftime("%H:%M")
        full_text = f"{text}\n  {ts}"

        lines = full_text.split("\n")
        max_chars = max(len(l) for l in lines)
        text_width = min(max_chars * 16 + 30, self._bubble_width - 90)
        line_count = 0
        for line in lines:
            line_count += max(1, -(-len(line) * 16 // (text_width - 20)))

        bubble_h = max(line_count * 22 + 24, 44)
        canvas.configure(height=bubble_h, width=text_width + 20)

        _draw_round_rect(canvas, 0, 2, text_width + 18, bubble_h - 2, r=14,
                          fill=C["bot_bubble"])
        canvas.create_text(text_width // 2 + 8, bubble_h // 2,
                            text=full_text, fill=C["darkest"],
                            font=("微软雅黑", 10), width=text_width - 20)
        self.root.after(50, self._scroll_bottom)

    def _scroll_bottom(self):
        self._msg_canvas.update_idletasks()
        self._msg_canvas.yview_moveto(1.0)

    # ════════════════════════════════════════
    #  连接设备
    # ════════════════════════════════════════
    def _connect_device(self):
        ip = self.device_ip.get().strip()
        if not ip:
            return
        self._add_bot_message(f"正在连接 {ip} ...")
        ok, msg = self.executor.connect(ip)
        if ok:
            self._connected = True
            self.conn_btn.config(bg="#27ae60", text="已连接 ✔")
            self.conn_status.config(text="● 已连接", fg="#27ae60")
            self._add_bot_message(f"✅ {msg}！现在可以控制设备啦～")
            self.executor.start_auto_reconnect()
        else:
            self._connected = False
            self._add_bot_message(f"❌ {msg}，请检查 IP 和设备是否在同一网络")

    # ════════════════════════════════════════
    #  文字指令 + 人格聊天
    # ════════════════════════════════════════
    def _send_text(self):
        text = self.input_entry.get().strip()
        if not text or text == "输入指令或聊天...":
            return
        self.input_entry.delete(0, "end")
        self._add_user_message(text)
        self._process_text(text)

    def _process_text(self, text):
        # 1. 尝试匹配指令
        cmd = match_command(text)
        num = match_numeric_command(text)

        if cmd or num:
            if not self._connected:
                self._add_bot_message(random.choice(NO_CONNECT_REPLIES))
                return
            if cmd:
                self._execute_action(cmd[0], None, alias=cmd[1])
            else:
                self._execute_action(num[0], num[1])
            return

        # 2. 一般聊天回复
        reply = self._chat_reply(text)
        self._add_bot_message(reply)

    def _chat_reply(self, text):
        """根据输入返回个性化回复"""
        t = text.strip().lower()
        for key, replies in CHAT_MAP.items():
            if key in t:
                return random.choice(replies)
        return random.choice(RANDOM_CHAT)

    # ════════════════════════════════════════
    #  指令执行
    # ════════════════════════════════════════
    def _execute_action(self, action_id, value=None, alias=""):
        try:
            feedback = self.executor.execute(action_id, value=value, alias=alias)
            self._add_bot_message(feedback)
            self._tts_speak(feedback)
        except Exception as e:
            self._add_bot_message(f"执行失败: {e}")



    # ════════════════════════════════════════
    #  语音
    # ════════════════════════════════════════
    def _toggle_voice(self):
        if self._active:
            self.listener.stop()
            self._active = False
            self.voice_btn.config(text="开启语音监听", bg="#8e44ad")
            self.voice_status.config(text="● 未启用", fg="#95a5a6")
        else:
            if not self._connected:
                self._add_bot_message(random.choice(NO_CONNECT_REPLIES))
                return
            self.listener = VoiceListener(
                threshold=self.cfg.get("voice_listener", {}).get("threshold_rms", 600),
                rate=self.cfg.get("voice_listener", {}).get("sample_rate", 16000),
                record_seconds=3, output_path="temp.wav",
                vad_threshold=self.cfg.get("voice_listener", {}).get("vad_prob_threshold", 0.5),
                silence_timeout_ms=self.cfg.get("voice_listener", {}).get("silence_timeout_ms", 800),
                max_record_seconds=self.cfg.get("voice_listener", {}).get("max_record_seconds", 6),
            )
            self.listener.start()
            self._active = True
            self.voice_btn.config(text="⏹ 停止监听", bg="#c0392b")
            self.voice_status.config(text="● 监听中", fg="#27ae60")

    def _poll(self):
        if self._active and not self._processing:
            path = self.listener.get_next() if self.listener else None
            if path:
                self._process_audio(path)
        self.root.after(200, self._poll)

    def _process_audio(self, filepath):
        self._processing = True
        self.voice_status.config(text="● 处理中...", fg="#e67e22")
        threading.Thread(target=self._do_voice_process, args=(filepath,),
                         daemon=True).start()

    def _do_voice_process(self, filepath):
        asr = self._load_asr()
        if asr:
            text = asr.recognize(filepath)
        else:
            text = self._fallback_asr(filepath)

        if not text:
            self.root.after(0, lambda: self._voice_done(None))
            return

        self.root.after(0, lambda: self._add_user_message(f"🎤 {text}"))

        is_wake, wake_word = detect_wake_word(text)
        now = time.time()
        in_window = (now - self._last_wake_time) < self._wake_window
        cmd = match_command(text)
        num = match_numeric_command(text)

        if is_wake and (cmd or num):
            self._last_wake_time = now
            resp = get_random_wake_response()
            self.root.after(0, lambda: self._add_bot_message(resp))
            self.root.after(0, lambda: self._tts_speak(resp))
            if cmd:
                self.root.after(0, lambda: self._execute_action(cmd[0], None, alias=cmd[1]))
            else:
                self.root.after(0, lambda: self._execute_action(num[0], num[1]))
            self.root.after(0, lambda: self._voice_done("done"))
            return

        if is_wake:
            self._last_wake_time = now
            resp = get_random_wake_response()
            self.root.after(0, lambda: self._add_bot_message(resp))
            self.root.after(0, lambda: self._tts_speak(resp))
            self.root.after(0, lambda: self._voice_done("wake"))
            return

        if cmd or num:
            if not in_window:
                self.root.after(0, lambda: self._add_bot_message(
                    "请先说「你好优优」唤醒我，然后再下指令哦～"))
                self.root.after(0, lambda: self._voice_done(None))
                return
            if cmd:
                self.root.after(0, lambda: self._execute_action(cmd[0], None, alias=cmd[1]))
            else:
                self.root.after(0, lambda: self._execute_action(num[0], num[1]))
            self.root.after(0, lambda: self._voice_done("done"))
            return

        # 未匹配 → 聊天回复
        reply = self._chat_reply(text)
        self.root.after(0, lambda: self._add_bot_message(reply))
        self.root.after(0, lambda: self._voice_done("chat"))

    def _voice_done(self, msg):
        self._processing = False
        if self._active:
            self.voice_status.config(text="● 监听中", fg="#27ae60")

    def _load_asr(self):
        if self._asr_model is None:
            try:
                from asr_inference import AsrInference
                self._asr_model = AsrInference()
            except Exception:
                self._asr_model = False
        return self._asr_model if self._asr_model else None

    def _fallback_asr(self, filepath):
        print(f"[Fallback ASR] 收到音频: {filepath}")
        print("[Fallback ASR] 输入模拟文本 (回车跳过): ", end="")
        try:
            return input().strip() or None
        except EOFError:
            return None

    def _tts_speak(self, text):
        """TTS 语音合成 + 播放"""
        try:
            from tts_speak import speak
            threading.Thread(target=speak, args=(text,), daemon=True).start()
        except Exception as e:
            print(f"[TTS] {text} (播放失败: {e})")

    # ════════════════════════════════════════
    #  指令说明弹窗
    # ════════════════════════════════════════
    def _show_help(self):
        win = tk.Toplevel(self.root)
        win.title("📋 指令说明")
        win.geometry("600x620")
        win.configure(bg=C["blue1"])
        win.attributes("-alpha", 0.97)

        header = tk.Frame(win, bg=C["darkest"], height=60)
        header.pack(fill="x")
        header.pack_propagate(False)
        tk.Label(header, text="  可用指令列表", font=("微软雅黑", 13, "bold"),
                 fg="white", bg=C["darkest"]).pack(side="left", padx=16, pady=14)

        canvas = tk.Canvas(win, bg=C["blue1"], highlightthickness=0)
        scroll = ttk.Scrollbar(win, orient="vertical", command=canvas.yview)
        content = tk.Frame(canvas, bg=C["blue1"])
        content.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.create_window((0, 0), window=content, anchor="nw", width=580)
        canvas.configure(yscrollcommand=scroll.set)
        canvas.pack(side="left", fill="both", expand=True, padx=8)
        scroll.pack(side="right", fill="y")
        win.bind("<MouseWheel>", lambda e: canvas.yview_scroll(int(-1 * e.delta / 120), "units"))

        categories = [
            ("📱 基础操作", ["lock_screen", "go_home", "go_back", "mute", "unmute"]),
            ("🔆 亮度与音量", ["brightness_up", "brightness_down", "volume_up",
                "volume_down"]),
            ("⚡ 快捷开关", ["toggle_bluetooth", "toggle_eye_care", "toggle_night_mode"]),
            ("📦 打开应用", ["open_bilibili", "open_qq", "open_kugou", "open_camera",
                "open_settings"]),
            ("👆 滑动操作", ["swipe_up", "swipe_down", "swipe_left", "swipe_right"]),
            ("🎵 媒体控制", ["media_play_pause", "media_next", "media_previous"]),
            ("📸 相机", ["camera_shoot"]),
        ]

        for cat_name, actions in categories:
            tk.Label(content, text=cat_name, font=("微软雅黑", 11, "bold"),
                     fg=C["darkest"], bg=C["cyan1"], anchor="w").pack(fill="x",
                     padx=10, pady=(10, 2), ipady=4)

            for act in actions:
                label = TRAINING_LABELS.get(act, act)
                aliases = COMMAND_ALIASES.get(act, [])
                alias_str = "、".join(aliases[:4])
                if len(aliases) > 4:
                    alias_str += f" ...共 {len(aliases)} 种说法"

                item = tk.Frame(content, bg="white")
                item.pack(fill="x", padx=12, pady=1)
                tk.Label(item, text=f"  {label}", font=("微软雅黑", 10, "bold"),
                         fg=C["dark"], bg="white", anchor="w", width=12).pack(
                         side="left", padx=4, pady=2)
                tk.Label(item, text=alias_str, font=("微软雅黑", 9),
                         fg="#95a5a6", bg="white", anchor="w").pack(
                         side="left", padx=4, pady=2)

        tk.Button(win, text="关闭", font=("微软雅黑", 10, "bold"),
                  bg=C["dark"], fg="white", relief="flat",
                  activebackground=C["darkest"],
                  command=win.destroy, cursor="hand2").pack(pady=12, ipadx=30, ipady=4)


if __name__ == "__main__":
    app = ChatUI()
    app.root.mainloop()
