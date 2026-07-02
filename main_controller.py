"""
主控制器：集成语音监听、ASR识别、命令匹配、ADB执行、TTS反馈。
作为 VoiceControlPanel 的语音扩展层运行。
"""
import tkinter as tk
from tkinter import ttk
import threading
import time
import os

from voice_listener import VoiceListener
from adb_executor import get_config
# ASR和TTS模块将在模型训练完成后接入
# from asr_inference import recognize
# from tts_inference import synthesize


class SpeechController:
    """语音控制主控器，挂载到 VoiceControlPanel 上"""

    def __init__(self, control_panel):
        self.panel = control_panel
        vl_cfg = get_config().get("voice_listener", {})
        self.listener = VoiceListener(
            threshold=vl_cfg.get("threshold_rms", 600),
            rate=vl_cfg.get("sample_rate", 16000),
            record_seconds=3,
            output_path="temp.wav",
            vad_threshold=vl_cfg.get("vad_prob_threshold", 0.5),
            silence_timeout_ms=vl_cfg.get("silence_timeout_ms", 800),
            max_record_seconds=vl_cfg.get("max_record_seconds", 6),
        )

        # 状态标志
        self._active = False          # 语音监听是否激活
        self._processing = False      # 是否正在处理中
        self._last_wake_time = 0      # 上次唤醒时间，用于唤醒后等指令
        self._wake_window = get_config().get("wake_window_seconds", 8)  # 唤醒后等指令窗口
        self._awaiting_command = False

        # 添加语音控制UI
        self._build_voice_ui()

        # 定时器轮询录音队列
        self._poll()

    def _build_voice_ui(self):
        """在控制面板中添加语音控制区域"""
        container = self.panel.scrollable_frame

        voice_frame = ttk.LabelFrame(container, text="🎙️ 语音控制 (优优助手)", padding=10)
        voice_frame.pack(padx=20, pady=10, fill="x")

        # 控制按钮行
        btn_row = ttk.Frame(voice_frame)
        btn_row.pack(fill="x", pady=2)

        self.voice_btn = ttk.Button(btn_row, text="🎤 开启语音监听",
                                    command=self.toggle_listening)
        self.voice_btn.pack(side="left", padx=5)

        self.voice_status = ttk.Label(btn_row, text="未启用",
                                      foreground="gray", font=('微软雅黑', 10, 'bold'))
        self.voice_status.pack(side="left", padx=20)

        # 语音状态显示
        status_row = ttk.Frame(voice_frame)
        status_row.pack(fill="x", pady=2)
        ttk.Label(status_row, text="识别结果:").pack(side="left")
        self.recog_label = ttk.Label(status_row, text="—",
                                     foreground="blue", font=('微软雅黑', 10))
        self.recog_label.pack(side="left", padx=10)

        wake_row = ttk.Frame(voice_frame)
        wake_row.pack(fill="x", pady=2)
        ttk.Label(wake_row, text="唤醒状态:").pack(side="left")
        self.wake_label = ttk.Label(wake_row, text="—",
                                    foreground="green", font=('微软雅黑', 10))
        self.wake_label.pack(side="left", padx=10)

    def toggle_listening(self):
        """开启/关闭语音监听"""
        if self._active:
            self.listener.stop()
            self._active = False
            self.voice_btn.config(text="🎤 开启语音监听")
            self.voice_status.config(text="未启用", foreground="gray")
            self.panel.display_result("🔇 语音监听已关闭")
        else:
            if not self.panel.check_connection():
                return
            vl_cfg = get_config().get("voice_listener", {})
            self.listener = VoiceListener(
                threshold=vl_cfg.get("threshold_rms", 600),
                rate=vl_cfg.get("sample_rate", 16000),
                record_seconds=3,
                output_path="temp.wav",
                vad_threshold=vl_cfg.get("vad_prob_threshold", 0.5),
                silence_timeout_ms=vl_cfg.get("silence_timeout_ms", 800),
                max_record_seconds=vl_cfg.get("max_record_seconds", 6),
            )
            self.listener.start()
            self._active = True
            self.voice_btn.config(text="⏹️ 关闭语音监听")
            self.voice_status.config(text="监听中...", foreground="green")
            self.panel.display_result("🎤 语音监听已开启，试试说「优优」唤醒我")

    def _poll(self):
        """定时轮询录音队列（由tkinter的after驱动）"""
        if self._active and not self._processing:
            path = self.listener.get_next()
            if path:
                self._process_audio(path)

        self.panel.root.after(200, self._poll)

    def _process_audio(self, filepath):
        """处理录音文件：ASR → 唤醒检测 → 命令匹配 → 执行"""
        self._processing = True
        self.voice_status.config(text="处理中...", foreground="orange")

        threading.Thread(target=self._do_process, args=(filepath,),
                         daemon=True).start()

    def _do_process(self, filepath):
        """在线程中执行处理流程"""
        text = self._asr_recognize(filepath)

        if not text:
            self.panel.root.after(0, lambda: self._on_done("未识别到语音"))
            return

        self.panel.root.after(0, lambda: self.recog_label.config(text=text))

        from command_mapper import (detect_wake_word, get_random_wake_response,
                                     match_command, match_numeric_command)

        now = time.time()
        in_window = (now - self._last_wake_time) < self._wake_window

        # 1. 检测唤醒词
        is_wake, wake_word = detect_wake_word(text)

        # 2. 尝试匹配指令（同一句话中可能同时有唤醒词和指令）
        cmd_result = match_command(text)
        num_result = match_numeric_command(text)

        # ── 情况A：同时有唤醒词 + 指令（如"优优调低亮度"）──
        if is_wake and (cmd_result or num_result):
            self._last_wake_time = now
            self._awaiting_command = True
            response = get_random_wake_response()
            self.panel.root.after(0, lambda: self.wake_label.config(
                text=f"已唤醒 ({wake_word})"))
            self.panel.root.after(0, lambda: self.panel.display_result(
                f"🎯 唤醒: {wake_word} → {response}"))
            self.panel.root.after(0, lambda: self._tts_speak(response))

            # 执行指令
            if cmd_result:
                action_id, alias, confidence = cmd_result
                self._execute_command(action_id, alias, confidence)
            else:
                action_id, value, feedback = num_result
                self._execute_numeric(action_id, value, feedback)
            return

        # ── 情况B：仅唤醒词 ──
        if is_wake and not cmd_result and not num_result:
            self._last_wake_time = now
            self._awaiting_command = True
            response = get_random_wake_response()
            self.panel.root.after(0, lambda: self.wake_label.config(
                text=f"已唤醒 ({wake_word})"))
            self.panel.root.after(0, lambda: self.panel.display_result(
                f"🎯 唤醒词: {wake_word} → {response}"))
            self.panel.root.after(0, lambda: self._tts_speak(response))
            self.panel.root.after(0, lambda: self._on_done(f"唤醒: {response}"))
            return

        # ── 情况C：仅指令（需在唤醒窗口内）──
        if cmd_result:
            action_id, alias, confidence = cmd_result
            if not in_window:
                self.panel.root.after(0, lambda: self.panel.display_result(
                    f"⚠️ 识别到「{alias}」但未唤醒，请先说「优优」"))
                self.panel.root.after(0, lambda: self._on_done("未唤醒"))
                return
            self._execute_command(action_id, alias, confidence)
            return

        if num_result:
            action_id, value, feedback = num_result
            if not in_window:
                self.panel.root.after(0, lambda: self.panel.display_result(
                    f"⚠️ 识别到数值指令但未唤醒，请先说「优优」"))
                self.panel.root.after(0, lambda: self._on_done("未唤醒"))
                return
            self._execute_numeric(action_id, value, feedback)
            return

        # ── 情况D：无匹配 ──
        self.panel.root.after(0, lambda: self._on_done(f"未识别: {text}"))

    def _execute_command(self, action_id, alias, confidence):
        """执行普通指令"""
        feedback = self.panel.voice_execute(action_id, alias=alias)
        if feedback:
            self.panel.root.after(0, lambda: self.panel.display_result(
                f"🎯 匹配: {alias} ({confidence:.2f}) → {feedback}"))
            self.panel.root.after(0, lambda: self._tts_speak(feedback))
            self.panel.root.after(0, lambda: self._on_done(f"已执行: {feedback}"))
        else:
            self.panel.root.after(0, lambda: self._on_done("执行失败"))

    def _execute_numeric(self, action_id, value, feedback):
        """执行数值型指令"""
        result = self.panel.voice_execute(action_id, value=value)
        self.panel.root.after(0, lambda: self.panel.display_result(
            f"🎯 数值指令: {action_id}={value} → {feedback}"))
        self.panel.root.after(0, lambda: self._tts_speak(feedback))
        self.panel.root.after(0, lambda: self._on_done(f"已执行: {feedback}"))

    def _on_done(self, msg):
        """处理完成，恢复状态"""
        self._processing = False
        if self._active:
            self.voice_status.config(text="监听中...", foreground="green")

    # ── ASR 接口 ──
    _asr_model = None

    def _load_asr(self):
        """延迟加载 ASR 模型（训练完成后自动生效）"""
        if self._asr_model is None:
            try:
                from asr_inference import AsrInference
                self._asr_model = AsrInference()
                self.panel.display_result("🤖 ASR 模型已加载")
            except Exception:
                self._asr_model = False  # 标记加载失败，不再重试
        return self._asr_model if self._asr_model else None

    def _asr_recognize(self, filepath):
        """
        ASR 语音识别 → 文本。
        优先加载微调后的模型，不存在则使用模拟模式。
        """
        asr = self._load_asr()
        if asr:
            return asr.recognize(filepath)
        return self._mock_asr(filepath)

    def _mock_asr(self, filepath):
        """模拟ASR（模型未训练时用于调试），训练完成后不再走这里"""
        print(f"[Mock ASR] 收到音频: {filepath}")
        print("[Mock ASR] 请输入模拟识别文本 (回车=跳过): ", end="")
        try:
            text = input().strip()
            return text if text else None
        except EOFError:
            return None

    # ── TTS 接口 ──

    def _tts_speak(self, text):
        """TTS 语音合成 + 播放，委托给统一 TTS 模块"""
        try:
            from tts_speak import speak
            import threading
            threading.Thread(target=speak, args=(text,), daemon=True).start()
        except Exception as e:
            print(f"[TTS] 播放失败: {e}", flush=True)
            print(f"[Mock TTS] 回退播放: {text}")


def launch():
    """
    启动完整的语音控制面板。
    替代直接运行 control_panel.py 的 main 部分。
    """
    from control_panel import VoiceControlPanel
    root = tk.Tk()
    panel = VoiceControlPanel(root)
    speech = SpeechController(panel)  # noqa: F841  挂载语音控制
    root.mainloop()


if __name__ == "__main__":
    launch()
