"""
ASR 推理 — 自训练 Conformer 模型 (集成Token级白名单纠错)
"""
import os
import sys
import torch
import torch.nn as nn
import torchaudio
import numpy as np

SAMPLE_RATE = 16000
N_MELS = 80
MODEL_PATH = "conformer_finetuned/best_model.pt"

# 训练数据统计（用于音频预处理归一化）
_TRAIN_RMS_MEAN = 0.018
_TRAIN_PEAK_MEAN = 0.179
_TRAIN_RMS_STD = 0.009

# ⚠️ 必须与训练时完全一致的36条指令（顺序、内容均不可变）
LABELS = [
    "锁屏", "亮屏", "返回主页", "返回", "静音", "取消静音",
    "调高亮度", "调低亮度", "调高音量", "调低音量",
    "打开蓝牙", "关闭蓝牙", "蓝牙",
    "打开护眼模式", "关闭护眼模式", "护眼模式",
    "打开夜间模式", "关闭夜间模式", "夜间模式",
    "打开哔哩哔哩", "打开QQ", "打开酷狗",
    "打开相机", "打开设置", "打开控制中心",
    "上滑", "下滑", "左滑", "右滑",
    "播放", "暂停", "下一首", "上一首", "拍照",
    "你好优优", "嘿优优",
]


def _build_vocab():
    chars = set()
    for t in LABELS:
        chars.update(t)
    chars = ["<blank>", "<unk>"] + sorted(chars)
    return {c: i for i, c in enumerate(chars)}


try:
    c2i = _build_vocab()
    i2c = {i: c for c, i in c2i.items()}
except Exception:
    c2i, i2c = {}, {}


class ConformerASR(nn.Module):
    def __init__(self, num_classes):
        super().__init__()
        self.conformer = torchaudio.models.Conformer(
            input_dim=N_MELS, num_heads=4, ffn_dim=512,
            num_layers=8, depthwise_conv_kernel_size=31)
        self.linear = nn.Linear(N_MELS, num_classes)

    def forward(self, x, lengths):
        x, _ = self.conformer(x, lengths)
        return self.linear(x).log_softmax(2)


class AsrInference:
    def __init__(self):
        self.device = "cuda" if torch.cuda.is_available() else "cpu"
        print(f"[Conformer] 设备: {self.device}", flush=True)

        checkpoint = torch.load(MODEL_PATH, map_location=self.device, weights_only=False)
        # 优先使用checkpoint中保存的词表，避免本地LABELS顺序不一致导致解码乱码
        self.vocab = checkpoint.get("vocab", c2i)
        self.ivocab = {i: c for c, i in self.vocab.items()}

        self.model = ConformerASR(len(self.vocab)).to(self.device)
        self.model.load_state_dict(checkpoint["model"])
        self.model.eval()
        print(f"[Conformer] 模型加载成功 (epoch {checkpoint.get('epoch','?')})", flush=True)

        # ✅ 预计算白名单token集合（仅初始化时执行一次，推理零开销）
        self.valid_token_set = {
            tuple([self.vocab[ch] for ch in cmd])
            for cmd in LABELS
        }

        self.mel = torchaudio.transforms.MelSpectrogram(
            sample_rate=SAMPLE_RATE, n_mels=N_MELS).to(self.device)

    def recognize(self, audio_path):
        return self._recognize_impl(audio_path, return_debug=False)

    def recognize_with_debug(self, audio_path):
        """返回 (text, conf, debug_dict)，debug 包含原始解码、音频时长、纠错详情"""
        text, conf, debug = self._recognize_impl(audio_path, return_debug=True)
        return text, conf, debug

    def _recognize_impl(self, audio_path, return_debug=False):
        audio, sr = torchaudio.load(audio_path)
        duration_sec = audio.shape[-1] / sr
        if sr != SAMPLE_RATE:
            audio = torchaudio.functional.resample(audio, sr, SAMPLE_RATE)
        audio = audio.squeeze(0)

        # 音频统计（仅用于 debug，不做预处理）
        orig_rms = audio.pow(2).mean().sqrt().item()
        orig_peak = audio.abs().max().item()

        audio = audio.to(self.device)

        # ✅ 保留原版已验证正确的特征提取逻辑
        feat = torch.log(self.mel(audio) + 1e-8).T.unsqueeze(0)
        lengths = torch.tensor([feat.size(1)], dtype=torch.long, device=self.device)

        with torch.no_grad():
            out = self.model(feat, lengths)  # log_softmax
        pred = out.argmax(-1).squeeze(0)

        # ✅ Token级CTC贪心解码（先原始解码，再判断是否需要纠错）
        tokens, confs, prev = [], [], -1
        for t, p in enumerate(pred.tolist()):
            if p != prev and p != 0:
                tokens.append(p)
                confs.append(torch.exp(out[0, t, p]).item())
            prev = p
        raw_conf = float(np.mean(confs)) if confs else 0.0
        raw_text = "".join([self.ivocab.get(t, "") for t in tokens])

        # ✅ 白名单纠错 + 置信度
        tok_tuple = tuple(tokens)
        corrected = False
        edit_dist = 0
        if tok_tuple not in self.valid_token_set:
            best = min(
                self.valid_token_set,
                key=lambda x: sum(a != b for a, b in zip(x, tok_tuple)) + abs(len(x) - len(tok_tuple))
            )
            edit_dist = sum(a != b for a, b in zip(best, tok_tuple)) + abs(len(best) - len(tok_tuple))
            tokens = list(best)
            confidence = raw_conf * (0.6 ** edit_dist)
            corrected = True
        else:
            confidence = raw_conf

        final_text = "".join([self.ivocab.get(t, "") for t in tokens])

        if return_debug:
            debug = {
                "raw_text": raw_text,
                "raw_conf": round(raw_conf, 4),
                "corrected": corrected,
                "edit_dist": edit_dist,
                "duration_sec": round(duration_sec, 3),
                "sample_rate": sr,
                "num_frames": int(feat.size(1)),
                "orig_rms": round(orig_rms, 4),
                "orig_peak": round(orig_peak, 4),
            }
            return final_text, confidence, debug
        return final_text, confidence


def main():
    asr = AsrInference()
    for p in sys.argv[1:]:
        text, conf = asr.recognize(p)
        print(f"  {p} -> [{text}] (置信度: {conf:.3f})")


if __name__ == "__main__":
    main()