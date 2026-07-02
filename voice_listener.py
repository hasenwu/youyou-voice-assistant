"""
语音监听模块：后台线程持续监听麦克风，Silero VAD 触发录音，
支持语音端点检测（静音自动截断），录音完成后通过队列通知主线程处理。
降级策略：Silero VAD 不可用时自动回退到 RMS 能量阈值检测。
"""
import pyaudio
import wave
import numpy as np
import threading
import queue
from collections import deque


# ── Silero VAD 全局惰性加载 ──
_vad_model = None
_vad_utils = None
_vad_lock = threading.Lock()
_vad_failed = False  # 标记加载失败，避免重复尝试


def load_vad_model():
    """
    惰性加载 Silero VAD 模型（首次调用约 2-3s）。
    失败时自动降级到 RMS 模式，不阻塞主流程。
    """
    global _vad_model, _vad_utils, _vad_failed
    if _vad_model is not None:
        return _vad_model, _vad_utils
    if _vad_failed:
        return None, None
    with _vad_lock:
        if _vad_model is not None:
            return _vad_model, _vad_utils
        if _vad_failed:
            return None, None
        try:
            import torch
            model, utils = torch.hub.load(
                repo_or_dir='snakers4/silero-vad',
                model='silero_vad',
                trust_repo=True,
            )
            model.eval()
            _vad_model = model
            _vad_utils = utils
            print("[VoiceListener] Silero VAD 模型加载成功", flush=True)
            return _vad_model, _vad_utils
        except Exception as e:
            _vad_failed = True
            print(f"[VoiceListener] Silero VAD 加载失败 ({e})，降级为 RMS 模式", flush=True)
            return None, None


class VoiceListener:
    """
    后台持续监听麦克风，将录制完成的文件路径放入队列供主线程消费。
    支持两种 VAD 模式：
      ① Silero VAD（默认）：神经网络语音检测 + 静音端点自动截断
      ② RMS 能量阈值（降级）：简单能量门限触发固定时长录音
    """

    def __init__(self, threshold=800, chunk=1024, rate=16000, channels=1,
                 record_seconds=3, prebuffer_ms=500, output_path="temp.wav",
                 vad_threshold=0.5, silence_timeout_ms=800, max_record_seconds=6):
        """
        Args:
            threshold:           RMS 降级模式下的能量阈值
            chunk:               每次读取的采样帧数
            rate:                采样率
            channels:            声道数
            record_seconds:      RMS 降级模式下的固定录音时长
            prebuffer_ms:        预缓冲时长（毫秒）
            output_path:         输出 WAV 文件路径
            vad_threshold:       Silero VAD 语音判定概率阈值 (0~1)，默认 0.5
            silence_timeout_ms:  VAD 模式下静音多久后自动截断（毫秒），默认 800
            max_record_seconds:  VAD 模式下单次录音最大时长（秒），默认 6
        """
        self.threshold = threshold
        self.chunk = chunk
        self.rate = rate
        self.channels = channels
        self.format_val = pyaudio.paInt16
        self.record_seconds = record_seconds
        self.prebuffer_ms = prebuffer_ms
        self.prebuffer_chunks = int((prebuffer_ms / 1000) * rate / chunk)
        self.output_path = output_path

        # VAD 参数
        self.vad_threshold = vad_threshold
        self.silence_chunks = int(silence_timeout_ms / 1000 * rate / chunk)
        self.max_record_chunks = int(max_record_seconds * rate / chunk)

        self._recording = False
        self._lock = threading.Lock()
        self._queue = queue.Queue()
        self._running = False
        self._thread = None
        self._p = None
        self._stream = None
        self._ring = deque(maxlen=self.prebuffer_chunks)
        self._vad_mode = None  # True=Silero VAD, False=RMS, 首次录音时自动检测

    def start(self):
        """启动后台监听线程"""
        if self._running:
            return
        self._running = True
        self._thread = threading.Thread(target=self._listen_loop, daemon=True)
        self._thread.start()

    def stop(self):
        """停止监听并释放资源"""
        self._running = False
        if self._stream:
            try:
                self._stream.stop_stream()
                self._stream.close()
            except Exception:
                pass
            self._stream = None
        if self._p:
            try:
                self._p.terminate()
            except Exception:
                pass
            self._p = None
        print("[VoiceListener] 监听已停止", flush=True)

    def get_next(self):
        """非阻塞获取下一个录音文件路径，无则返回None"""
        try:
            return self._queue.get_nowait()
        except queue.Empty:
            return None

    # ── VAD 辅助方法 ──

    def _get_speech_prob(self, data_bytes, model):
        """将 int16 PCM 音频送入 Silero VAD，返回语音概率"""
        import torch
        audio = np.frombuffer(data_bytes, dtype=np.int16).astype(np.float32) / 32768.0
        tensor = torch.from_numpy(audio)
        with torch.no_grad():
            return model(tensor, self.rate).item()

    def _save_wav(self, frames):
        """将帧列表保存为 WAV 文件并入队"""
        wf = wave.open(self.output_path, "wb")
        wf.setnchannels(self.channels)
        wf.setsampwidth(self._p.get_sample_size(self.format_val))
        wf.setframerate(self.rate)
        wf.writeframes(b"".join(frames))
        wf.close()
        self._queue.put(self.output_path)

    # ── 核心监听循环 ──

    def _listen_loop(self):
        """后台监听主循环：自动选择 VAD 模式，VAD 触发录音 + 静音端点截断"""
        import torch  # 顶层导入，VAD 和 RMS 模式的张量转换都需要

        self._p = pyaudio.PyAudio()
        self._stream = self._p.open(
            format=self.format_val,
            channels=self.channels,
            rate=self.rate,
            input=True,
            frames_per_buffer=self.chunk
        )

        # 首次启动时尝试加载 VAD
        model, _ = load_vad_model()
        self._vad_mode = model is not None
        if self._vad_mode:
            print("[VoiceListener] 使用 Silero VAD 模式（神经网络语音检测）", flush=True)
        else:
            print("[VoiceListener] 使用 RMS 能量阈值模式（降级）", flush=True)

        total_chunks_rms = int(self.rate / self.chunk * self.record_seconds)

        try:
            while self._running:
                data = self._stream.read(self.chunk, exception_on_overflow=False)
                self._ring.append(data)

                # ── 语音活动检测 ──
                if self._vad_mode and model is not None:
                    try:
                        prob = self._get_speech_prob(data, model)
                        speech_detected = prob > self.vad_threshold
                    except Exception:
                        # VAD 推理异常，本帧降级为 RMS
                        audio = np.frombuffer(data, dtype=np.int16)
                        rms = np.sqrt(np.mean(audio.astype(np.float64) ** 2))
                        speech_detected = rms > self.threshold
                else:
                    audio = np.frombuffer(data, dtype=np.int16)
                    rms = np.sqrt(np.mean(audio.astype(np.float64) ** 2))
                    speech_detected = rms > self.threshold

                if speech_detected and not self._recording:
                    self._recording = True
                    frames = list(self._ring)
                    self._ring.clear()
                    print(f"[VoiceListener] 检测到语音，开始录音... "
                          f"(预缓冲 {len(frames)} chunks, "
                          f"{'VAD' if self._vad_mode else 'RMS'} 模式)", flush=True)

                    if self._vad_mode:
                        # ── VAD 模式：录到静音超时或最大时长 ──
                        silence_count = 0
                        recorded = 0
                        while recorded < self.max_record_chunks and self._running:
                            try:
                                d = self._stream.read(self.chunk, exception_on_overflow=False)
                            except Exception:
                                break
                            frames.append(d)
                            recorded += 1
                            try:
                                p = self._get_speech_prob(d, model)
                                if p < self.vad_threshold * 0.6:
                                    silence_count += 1
                                else:
                                    silence_count = 0
                            except Exception:
                                pass  # 推理异常不中断录音
                            if silence_count >= self.silence_chunks and recorded > 5:
                                break  # 静音超时，结束录音

                        dur = len(frames) * self.chunk / self.rate
                        print(f"[VoiceListener] 录音结束 (VAD 静音截断) "
                              f"→ {self.output_path} ({dur:.1f}s)", flush=True)
                    else:
                        # ── RMS 降级模式：固定时长录音 ──
                        for _ in range(total_chunks_rms):
                            try:
                                d = self._stream.read(self.chunk, exception_on_overflow=False)
                                frames.append(d)
                            except Exception:
                                break
                        print(f"[VoiceListener] 录音结束 (RMS 固定时长) "
                              f"→ {self.output_path}", flush=True)

                    self._save_wav(frames)
                    self._recording = False

        except Exception as e:
            print(f"[VoiceListener] 监听异常: {e}", flush=True)
        finally:
            if self._stream:
                self._stream.stop_stream()
                self._stream.close()
            if self._p:
                self._p.terminate()


if __name__ == "__main__":
    import time
    listener = VoiceListener()
    listener.start()
    print("开始监听，说话测试... (Ctrl+C 退出)")
    try:
        while True:
            path = listener.get_next()
            if path:
                print(f"主线程收到录音: {path}")
            time.sleep(0.1)
    except KeyboardInterrupt:
        listener.stop()
