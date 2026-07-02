"""
临时录音测试工具 — 回车录音 → 即刻识别 → 循环
"""
import pyaudio
import wave
import os

RATE = 16000
CHUNK = 1024
RECORD_SECONDS = 2
TEMP_FILE = "temp_test.wav"

from asr_inference_onnx import AsrInferenceONNX

print("[1/2] 加载 ONNX 模型...")
asr = AsrInferenceONNX()
print("[2/2] 就绪！\n")

while True:
    input("🎤 按回车开始录音（说一条指令，如'调高音量'）...")

    p = pyaudio.PyAudio()
    stream = p.open(format=pyaudio.paInt16, channels=1, rate=RATE,
                    input=True, frames_per_buffer=CHUNK)
    print("⏺️  录音中... 3秒")
    frames = []
    for _ in range(0, int(RATE / CHUNK * RECORD_SECONDS)):
        frames.append(stream.read(CHUNK, exception_on_overflow=False))
    stream.stop_stream()
    stream.close()
    p.terminate()

    wf = wave.open(TEMP_FILE, "wb")
    wf.setnchannels(1)
    wf.setsampwidth(pyaudio.PyAudio().get_sample_size(pyaudio.paInt16))
    wf.setframerate(RATE)
    wf.writeframes(b"".join(frames))
    wf.close()

    result, conf = asr.recognize(TEMP_FILE)
    bar = "█" * int(conf * 20)
    print(f"📢 识别结果: [{result}]  置信度: {conf:.3f} {bar}")
