"""
TTS 语音合成 — 三级降级链
① 离线 WAV (<1ms) → ② edge-tts (~2s) → ③ CosyVoice GPU 兜底（网络故障时）
"""
import hashlib
import os
import time
import tempfile
import threading
import winsound

WAV_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "tts_output")
os.makedirs(WAV_DIR, exist_ok=True)

# ── CosyVoice 实时合成（惰性加载）──
_cosyvoice = None
_cosyvoice_lock = threading.Lock()
_cosyvoice_spk = "中文女"
_cosyvoice_infer_lock = threading.Lock()  # 模型推理非线程安全，串行化


def _get_cosyvoice():
    """惰性加载 CosyVoice 模型（首次调用约 10s）"""
    global _cosyvoice, _cosyvoice_spk
    if _cosyvoice is not None:
        return _cosyvoice
    with _cosyvoice_lock:
        if _cosyvoice is not None:
            return _cosyvoice
        import sys
        COSYVOICE_DIR = r"C:\Users\吴哈森\CosyVoice"
        MATCHA_DIR = r"C:\Users\吴哈森\CosyVoice\third_party\Matcha-TTS"
        sys.path.insert(0, COSYVOICE_DIR)
        sys.path.insert(0, MATCHA_DIR)
        from cosyvoice.cli.cosyvoice import CosyVoice
        MODEL_DIR = r"E:\pychamprojects\speech_project\pretrained_models\CosyVoice-300M-SFT"
        print("[TTS] 正在加载 CosyVoice 模型（fp16 GPU，首次~15s）...", flush=True)
        _cosyvoice = CosyVoice(MODEL_DIR, fp16=True)
        speakers = _cosyvoice.list_available_spks()
        _cosyvoice_spk = "中文女" if "中文女" in speakers else speakers[0]
        print(f"[TTS] CosyVoice 就绪，音色: {_cosyvoice_spk}", flush=True)
    return _cosyvoice


def _speak_cosyvoice_live(text: str):
    """实时 CosyVoice GPU fp16 流式合成 + 播放，成功返回 True"""
    try:
        import torch
        import torchaudio
        import pyaudio
        import numpy as np
        cv = _get_cosyvoice()
        with _cosyvoice_infer_lock:
            chunks = list(cv.inference_sft(text, _cosyvoice_spk, stream=True, speed=1.2))
        if not chunks:
            return False
        # 流式播放：第一帧到来即开始播放
        pa = pyaudio.PyAudio()
        stream = pa.open(format=pyaudio.paFloat32, channels=1, rate=cv.sample_rate, output=True)
        for chunk in chunks:
            audio = chunk['tts_speech'].squeeze(0).cpu().numpy().astype(np.float32)
            stream.write(audio.tobytes())
        stream.stop_stream()
        stream.close()
        pa.terminate()
        return True
    except Exception as e:
        print(f"[TTS] CosyVoice 实时合成失败: {e}", flush=True)
        return False


def _hash(text: str) -> str:
    return hashlib.md5(text.encode()).hexdigest()[:12]


def speak(text: str):
    if not text:
        return
    t0 = time.time()

    # 1. 优先 CosyVoice 离线 WAV
    wav_path = os.path.join(WAV_DIR, f"{_hash(text)}.wav")
    if os.path.exists(wav_path):
        winsound.PlaySound(wav_path, winsound.SND_ASYNC | winsound.SND_FILENAME | winsound.SND_NODEFAULT)
        print(f"[TTS] {time.time()-t0:.3f}s WAV '{text[:12]}'", flush=True)
        return

    # 2. edge-tts（RTX4050 跑 CosyVoice RTF>5 太慢，网络 ~2s 远快于 GPU 推理 ~60s）
    if _fallback_edge_tts(text):
        print(f"[TTS] {time.time()-t0:.2f}s edge-tts '{text[:12]}'", flush=True)
        return

    # 3. CosyVoice GPU 兜底（网络不通时保证出声，慢但可靠）
    if _speak_cosyvoice_live(text):
        print(f"[TTS] {time.time()-t0:.2f}s CosyVoice live（兜底） '{text[:12]}'", flush=True)
        return

    print(f"[TTS] 所有方案均失败 '{text[:12]}'", flush=True)


def _fallback_edge_tts(text: str):
    """降级：edge-tts 合成 + winsound 播放，成功返回 True"""
    import asyncio
    import tempfile
    import ctypes

    mp3_path = os.path.join(tempfile.gettempdir(), f"uu_fb_{os.getpid()}.mp3")
    try:
        # 合成
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        import edge_tts
        loop.run_until_complete(edge_tts.Communicate(text, "zh-CN-XiaoxiaoNeural").save(mp3_path))
        loop.close()

        # winsound 只能播 WAV，用 MCI 播 MP3
        alias = f"uu_fb_{os.getpid()}"
        mci = ctypes.windll.winmm.mciSendStringW
        mci(f'open "{mp3_path}" type mpegvideo alias {alias}', None, 0, None)
        mci(f'play {alias} notify', None, 0, None)
        # 等播放完再清理
        def _cleanup():
            import time as _time
            _time.sleep(3)
            mci(f'close {alias}', None, 0, None)
            try:
                os.remove(mp3_path)
            except Exception:
                pass
        threading.Thread(target=_cleanup, daemon=True).start()
        return True
    except Exception as e:
        print(f"[TTS] edge-tts 失败: {e}", flush=True)
        try:
            os.remove(mp3_path)
        except Exception:
            pass
        return False


def speak_blocking(text: str):
    speak(text)


def preload_common():
    """后台预加载 CosyVoice 模型（避免首次动态合成卡顿）"""
    def _load():
        try:
            _get_cosyvoice()
            print("[TTS] CosyVoice 预加载完成", flush=True)
        except Exception as e:
            print(f"[TTS] CosyVoice 预加载失败（不影响WAV缓存）: {e}", flush=True)
    threading.Thread(target=_load, daemon=True).start()


# ── 全量高频反馈短语预缓存 ──
ALL_FEEDBACK_PHRASES = [
    # keyevent 反馈
    "已返回主页", "已返回", "已静音", "声音已恢复",
    "音量已调高", "音量已调低",
    "已播放", "已暂停", "播放/暂停", "下一首", "上一首", "拍照完成",
    "已上滑", "已下滑", "已左滑", "已右滑",
    "控制中心已打开",
    # 屏幕状态
    "屏幕已锁定", "屏幕已点亮",
    # 开关反馈
    "蓝牙已切换", "蓝牙已打开", "蓝牙已关闭",
    "护眼模式已切换", "护眼模式已打开", "护眼模式已关闭",
    "夜间模式已切换", "夜间模式已打开", "夜间模式已关闭",
    "蓝牙已经是打开状态", "蓝牙已经是关闭状态",
    "护眼模式已经是打开状态", "护眼模式已经是关闭状态",
    "夜间模式已经是打开状态", "夜间模式已经是关闭状态",
    # App 启动
    "已打开 B站", "已打开 QQ", "已打开 酷狗", "已打开 相机", "已打开 设置",
    # 亮度/音量调节
    "亮度已调高", "亮度已调低", "亮度调节失败",
    # 唤醒回应
    "你好，我是优优！", "在！", "你好，有何吩咐？",
    "干哈！", "我的老天爷，请问有什么可以帮到你的？", "你是在叫我吗？",
    # 低置信度拒识
    "嗯？我没听清，能再说一遍吗？",
    "未识别到语音，请大声一点～",
    # 通用
    "指令已执行", "执行失败",
]


def preload_all_feedback():
    """
    后台线程：用 CosyVoice 预生成所有高频反馈短语的 WAV 缓存。
    调用后所有指令反馈均可在 <1ms 内播放（离线 WAV 命中）。
    """
    def _generate():
        try:
            cv = _get_cosyvoice()
        except Exception as e:
            print(f"[TTS] 预缓存跳过（CosyVoice 不可用）: {e}", flush=True)
            return

        import torch
        import torchaudio

        generated = 0
        skipped = 0
        t0 = time.time()

        for phrase in ALL_FEEDBACK_PHRASES:
            wav_path = os.path.join(WAV_DIR, f"{_hash(phrase)}.wav")
            if os.path.exists(wav_path):
                skipped += 1
                continue
            try:
                with _cosyvoice_infer_lock:
                    chunks = list(cv.inference_sft(phrase, _cosyvoice_spk, stream=True, speed=1.2))
                if not chunks:
                    continue
                # 拼接所有 chunk
                audio_parts = []
                for chunk in chunks:
                    arr = chunk['tts_speech'].squeeze(0).cpu()
                    audio_parts.append(arr)
                full_audio = torch.cat(audio_parts, dim=-1).unsqueeze(0)
                # winsound 只支持 int16 PCM，必须转换
                full_audio = (full_audio * 32767).clamp(-32768, 32767).to(torch.int16)
                torchaudio.save(wav_path, full_audio, cv.sample_rate)
                generated += 1
                print(f"[TTS] 预缓存 {generated}: '{phrase}'", flush=True)
            except Exception as e:
                print(f"[TTS] 预缓存失败 '{phrase}': {e}", flush=True)

        elapsed = time.time() - t0
        print(f"[TTS] 预缓存完成: 生成 {generated} 条, 跳过 {skipped} 条 (已有), 耗时 {elapsed:.1f}s", flush=True)

    threading.Thread(target=_generate, daemon=True).start()


if __name__ == "__main__":
    speak("你好我是优优")
