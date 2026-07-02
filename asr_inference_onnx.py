"""
ASR ONNX 推理 — 基于 exported ONNX 模型，接口完全兼容 AsrInference
"""
import os
import torch
import torchaudio
import numpy as np
import onnxruntime as ort

SAMPLE_RATE = 16000
N_MELS = 80
ONNX_PATH = "conformer_asr.onnx"
MAX_FRAMES = 300

# 训练数据统计（用于音频预处理归一化）
_TRAIN_RMS_MEAN = 0.018   # 训练数据平均 RMS
_TRAIN_PEAK_MEAN = 0.179  # 训练数据平均 Peak
_TRAIN_RMS_STD = 0.009    # 训练数据 RMS 标准差

# 必须与训练时完全一致的36条指令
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


c2i = _build_vocab()
i2c = {i: c for c, i in c2i.items()}


class AsrInferenceONNX:
    """ONNX 推理引擎，接口与 asr_inference.AsrInference 完全一致"""

    def __init__(self, onnx_path=ONNX_PATH):
        self.onnx_path = onnx_path
        if not os.path.exists(onnx_path):
            raise FileNotFoundError(f"ONNX 模型不存在: {onnx_path}")

        so = ort.SessionOptions()
        so.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
        self.ort_session = ort.InferenceSession(
            onnx_path, so, providers=['CPUExecutionProvider'])

        self.input_names = [i.name for i in self.ort_session.get_inputs()]
        self.output_names = [o.name for o in self.ort_session.get_outputs()]
        print(f"[ONNX] 模型加载成功 | 输入: {self.input_names}", flush=True)

        # 词汇表
        self.vocab = c2i
        self.ivocab = i2c

        # 白名单 token 集合
        self.valid_token_set = {
            tuple([self.vocab[ch] for ch in cmd])
            for cmd in LABELS
        }

        # Mel 频谱（CPU）
        self.mel = torchaudio.transforms.MelSpectrogram(
            sample_rate=SAMPLE_RATE, n_mels=N_MELS)

        # 预热
        print("[ONNX] 预热推理...", flush=True)
        dummy_feat = np.zeros((1, MAX_FRAMES, N_MELS), dtype=np.float32)
        dummy_len = np.array([MAX_FRAMES], dtype=np.int64)
        self.ort_session.run(None, {self.input_names[0]: dummy_feat,
                                     self.input_names[1]: dummy_len})
        print("[ONNX] 预热完成", flush=True)

    def recognize(self, audio_path):
        """识别音频文件，返回 (指令文本, 置信度0~1)"""
        text, conf, _ = self._recognize_impl(audio_path, return_debug=False)
        return text, conf

    def recognize_with_debug(self, audio_path):
        """返回 (text, conf, debug_dict)"""
        text, conf, debug = self._recognize_impl(audio_path, return_debug=True)
        return text, conf, debug

    def _recognize_impl(self, audio_path, return_debug=False):
        """内部实现，return_debug=True 时额外返回 debug dict"""
        # 1. 加载音频
        audio, sr = torchaudio.load(audio_path)
        duration_sec = audio.shape[-1] / sr
        if sr != SAMPLE_RATE:
            audio = torchaudio.functional.resample(audio, sr, SAMPLE_RATE)
        audio = audio.squeeze(0)

        # 音频统计（仅用于 debug，不做预处理）
        orig_rms = audio.pow(2).mean().sqrt().item()
        orig_peak = audio.abs().max().item()

        # 2. Mel 特征提取
        feat = torch.log(self.mel(audio) + 1e-8).T.unsqueeze(0)  # (1, T, 80)
        actual_len = feat.size(1)

        # 3. Pad/Truncate 到 MAX_FRAMES
        if actual_len < MAX_FRAMES:
            pad = torch.zeros(1, MAX_FRAMES - actual_len, N_MELS)
            feat = torch.cat([feat, pad], dim=1)
        else:
            feat = feat[:, :MAX_FRAMES, :]
            actual_len = MAX_FRAMES

        feat_np = feat.numpy().astype(np.float32)
        feat_len_np = np.array([actual_len], dtype=np.int64)

        # 4. ONNX 推理
        onnx_out = self.ort_session.run(
            None, {self.input_names[0]: feat_np, self.input_names[1]: feat_len_np})[0]
        logits = onnx_out[0, :actual_len, :]  # log_softmax

        # 5. CTC 贪心解码（先做原始解码，再判断是否需要纠错）
        pred_ids = np.argmax(logits, axis=-1)
        tokens, confs, prev = [], [], -1
        for t, pid in enumerate(pred_ids.tolist()):
            if pid != prev and pid != 0:
                tokens.append(pid)
                confs.append(np.exp(logits[t, pid]))
            prev = pid

        # 6. Token 级白名单纠错 + 置信度
        tok_tuple = tuple(tokens)
        raw_conf = float(np.mean(confs)) if confs else 0.0
        raw_text = "".join([self.ivocab.get(t, "") for t in tokens])

        corrected = False
        edit_dist = 0
        if tok_tuple not in self.valid_token_set:
            # 需要纠错 → 编辑距离越大置信度越低
            best = min(
                self.valid_token_set,
                key=lambda x: sum(a != b for a, b in zip(x, tok_tuple)) + abs(len(x) - len(tok_tuple))
            )
            edit_dist = sum(a != b for a, b in zip(best, tok_tuple)) + abs(len(best) - len(tok_tuple))
            tokens = list(best)
            confidence = raw_conf * (0.6 ** edit_dist)  # 纠错1个token→×0.6, 2个→×0.36
            corrected = True
        else:
            # 无需纠错，模型直接输出了合法指令
            confidence = raw_conf

        text = "".join([self.ivocab.get(t, "") for t in tokens])

        if return_debug:
            debug = {
                "raw_text": raw_text,
                "raw_conf": round(raw_conf, 4),
                "corrected": corrected,
                "edit_dist": edit_dist,
                "duration_sec": round(duration_sec, 3),
                "sample_rate": sr,
                "num_frames": actual_len,
                "orig_rms": round(orig_rms, 4),
                "orig_peak": round(orig_peak, 4),
            }
            return text, confidence, debug
        return text, confidence, None


def main():
    asr = AsrInferenceONNX()
    import sys
    for p in sys.argv[1:]:
        text, conf = asr.recognize(p)
        print(f"  {p} -> [{text}] (置信度: {conf:.3f})")


if __name__ == "__main__":
    main()
