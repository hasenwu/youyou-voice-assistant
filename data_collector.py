"""
数据录制脚本 — 手动模式：回车键开始/停止录音
运行：python data_collector.py
"""
import pyaudio
import wave
import os
import time
import threading
from command_mapper import TRAINING_LABELS

SAMPLE_RATE = 16000
CHUNK = 1024
CHANNELS = 1
FORMAT = pyaudio.paInt16
REPEAT = 40
DATASET_DIR = "dataset"


class ManualRecorder:
    """回车键控制录音：按一次开始，再按一次停止"""

    def __init__(self):
        self.recording = False
        self.frames = []
        self.p = pyaudio.PyAudio()
        self.stream = self.p.open(format=FORMAT, channels=CHANNELS, rate=SAMPLE_RATE,
                                   input=True, frames_per_buffer=CHUNK)
        self._audio_thread = None

    def _capture_audio(self):
        """后台线程：持续读取音频"""
        while self.recording:
            try:
                data = self.stream.read(CHUNK, exception_on_overflow=False)
                self.frames.append(data)
            except Exception:
                break

    def record_block(self):
        """录制一段音频：等回车 → 开始录 → 等回车 → 停止"""
        input("    按 [回车] 开始录音...")
        print("    🔴 录音中... 说完了按 [回车] 停止", end="", flush=True)

        self.recording = True
        self.frames = []
        self._audio_thread = threading.Thread(target=self._capture_audio, daemon=True)
        self._audio_thread.start()

        input()
        self.recording = False
        if self._audio_thread:
            self._audio_thread.join(timeout=1)

        print("\r    已停止" + " " * 20)
        return b"".join(self.frames)

    def close(self):
        self.recording = False
        try:
            self.stream.stop_stream()
            self.stream.close()
        except Exception:
            pass
        try:
            self.p.terminate()
        except Exception:
            pass


def save_wav(p, path, data):
    wf = wave.open(path, "wb")
    wf.setnchannels(CHANNELS)
    wf.setsampwidth(p.get_sample_size(FORMAT))
    wf.setframerate(SAMPLE_RATE)
    wf.writeframes(data)
    wf.close()


def record():
    recorder = ManualRecorder()
    os.makedirs(DATASET_DIR, exist_ok=True)

    items = list(TRAINING_LABELS.items())
    total = len(items)
    print(f"\n{'='*60}")
    print(f"  手动录音模式 — 空格键控制")
    print(f"  {total} 条指令 × {REPEAT} 遍 = {total * REPEAT} 条")
    print(f"  按空格开始录音，再按空格停止")
    print(f"  ⚠️  请一字不差地说出提示文本")
    print(f"{'='*60}")

    for idx, (action_id, label) in enumerate(items, 1):
        cmd_dir = os.path.join(DATASET_DIR, action_id)
        os.makedirs(cmd_dir, exist_ok=True)
        existing = set(f for f in os.listdir(cmd_dir) if f.endswith(".wav"))
        # 收集已有的索引号
        done_idx = set()
        for fn in existing:
            try:
                done_idx.add(int(fn.replace(".wav", "")))
            except ValueError:
                pass
        # 找出第一个空缺
        missing = sorted(set(range(REPEAT)) - done_idx)
        start_count = len(done_idx)
        if not missing:
            print(f"\n[{idx}/{total}] {label} — 已完成 {start_count}/{REPEAT}，跳过")
            continue

        print(f"\n{'─'*50}")
        print(f"[{idx}/{total}] 请严格说: 「{label}」")
        print(f"  已录制: {start_count}/{REPEAT}（缺 {len(missing)} 个空洞）")
        print(f"{'─'*50}")

        for slot_idx in missing:
            print(f"\n  [{slot_idx+1}/{REPEAT}] 说的话: 「{label}」")
            data = recorder.record_block()
            path = os.path.join(cmd_dir, f"{slot_idx:04d}.wav")
            save_wav(recorder.p, path, data)
            dur = len(data) / (SAMPLE_RATE * 2)
            print(f"    ✅ {path} ({dur:.1f}秒)")
            time.sleep(0.3)

    recorder.close()

    # 生成 data.list
    lines = []
    for action_id, label in TRAINING_LABELS.items():
        d = os.path.join(DATASET_DIR, action_id)
        if not os.path.exists(d):
            continue
        for f in sorted(os.listdir(d)):
            if f.endswith(".wav"):
                key = f"{action_id}_{f.replace('.wav','')}"
                wav_path = os.path.abspath(os.path.join(d, f))
                lines.append(f'{{"key":"{key}","wav":"{wav_path}","txt":"{label}"}}')

    with open(os.path.join(DATASET_DIR, "data.list"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    print(f"\n✅ 完成！{len(lines)} 条 → {DATASET_DIR}/data.list")


if __name__ == "__main__":
    record()
