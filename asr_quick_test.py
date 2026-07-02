"""
=============================================================================
ASR 快速人耳验证脚本 (asr_quick_test.py)
=============================================================================

【用途说明】
本脚本专门用于 ASR 训练早期的"排雷"验证，核心目的只有一个：
  👉 加载训练过程中保存的 best_model.pt，对少量测试音频进行推理试听，
     以人耳效果判断模型是否真正学会了语音识别。

【为什么需要这个脚本？】
在 ASR（尤其是 CTC 架构）训练中，val_loss 极低（如 0.01）并不等于
模型可用。模型可能通过输出空白符或高频单字来"刷低"Loss，但实际
完全无法转录语音。这种"假对齐"只有人耳试听才能发现。

【本脚本 NOT 做什么】
- ❌ 不包含任何训练循环、优化器、学习率调度
- ❌ 不计算 CER/WER 等自动指标（早期验证阶段人耳比指标可靠）
- ❌ 不做批量评估，仅针对少量样本逐条打印结果
- ❌ 不会修改或覆盖任何已保存的 Checkpoint

【使用方法】
1. 确保下方 CONFIG 区域的参数与你的训练配置完全一致
2. 将 BEST_CKPT_PATH 指向你当前保存的最佳模型路径
3. 将 TEST_AUDIO_PATHS 替换为你自己的 5-10 条测试音频路径
4. 运行: python asr_quick_test.py
5. 逐条查看控制台输出的【预测文本】，用人耳判断识别质量

【判断标准】
- ✅ 真收敛：大部分句子能清晰转录，语义通顺
- ⚠️ 部分收敛：短句准确、长句崩溃 → 检查位置编码/注意力窗口
- ❌ 假对齐：全空白 / 单字重复 / 随机乱码 → 检查标签格式/CTC blank_id
=============================================================================
"""

import torch
import torchaudio
from pathlib import Path

# ========================= CONFIG 区域 =========================
BEST_CKPT_PATH = "conformer_finetuned/best_model.pt"
DEVICE = "cuda" if torch.cuda.is_available() else "cpu"
SAMPLE_RATE = 16000
NUM_MEL_BINS = 80
BLANK_ID = 0

# 测试音频 — 每个指令取一条
TEST_AUDIO_PATHS = [
    "dataset/lock_screen/0000.wav",
    "dataset/go_home/0000.wav",
    "dataset/brightness_up/0000.wav",
    "dataset/open_bilibili/0000.wav",
    "dataset/swipe_left/0000.wav",
]
# ===============================================================


def build_model():
    """直接导入训练时用的模型类"""
    from asr_train import ConformerASR, c2i
    model = ConformerASR(len(c2i)).to(DEVICE)
    return model, c2i


def load_audio(path: str) -> torch.Tensor:
    """加载并预处理单条音频为 Mel 特征"""
    waveform, sr = torchaudio.load(path)
    if sr != SAMPLE_RATE:
        resampler = torchaudio.transforms.Resample(orig_freq=sr, new_freq=SAMPLE_RATE)
        waveform = resampler(waveform)
    waveform = waveform.squeeze(0)
    mel_transform = torchaudio.transforms.MelSpectrogram(
        sample_rate=SAMPLE_RATE, n_mels=NUM_MEL_BINS)
    log_mel = torch.log(mel_transform(waveform) + 1e-8).T  # (T, n_mels)
    return log_mel.to(DEVICE)


@torch.no_grad()
def main():
    print("=" * 60)
    print("  ASR 快速人耳验证")
    print(f"  设备: {DEVICE} | Checkpoint: {BEST_CKPT_PATH}")
    print("=" * 60)

    model, c2i = build_model()
    i2c = {i: c for c, i in c2i.items()}
    checkpoint = torch.load(BEST_CKPT_PATH, map_location=DEVICE)
    model.load_state_dict(checkpoint["model"])
    model.eval()
    print(f"✅ 模型加载成功 (epoch {checkpoint.get('epoch','?')})\n")

    for audio_path in TEST_AUDIO_PATHS:
        path = Path(audio_path)
        if not path.exists():
            print(f"文件不存在，跳过: {audio_path}")
            continue

        mel = load_audio(str(path)).unsqueeze(0)  # (1, T, n_mels)
        lengths = torch.tensor([mel.size(1)], dtype=torch.long).to(DEVICE)
        logits = model(mel, lengths)               # (1, T, vocab_size)
        pred = logits.argmax(-1).squeeze(0)         # (T,)

        # CTC 贪心解码
        decoded = []
        prev = -1
        for p in pred.tolist():
            if p != prev and p != BLANK_ID:
                decoded.append(i2c.get(p, ""))
            prev = p
        text = "".join(decoded)

        print(f"  {path.name} -> [{text}]")

    print("\n根据上方输出的人耳效果判断模型状态，而非 Loss 数字。")


if __name__ == "__main__":
    main()