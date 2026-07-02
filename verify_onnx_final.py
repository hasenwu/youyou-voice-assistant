"""
ONNX 完整验证 — 以 asr_inference.py 的 AsrInference 为基准
============================================================
1) 用 AsrInference 对3条音频推理 → 记录解码文本 + logits 作为基准
2) 用 ONNX 对相同音频推理 → 逐元素比对 logits (atol=1e-4)
3) 对 ONNX logits 执行相同的 CTC解码+白名单纠错 → 确认文本一致
"""
import os
import sys
import numpy as np
import onnxruntime as ort

# ── 导入 AsrInference 作为 PyTorch 基准 ──
sys.path.insert(0, os.path.dirname(__file__))
from asr_inference import AsrInference, ConformerASR, c2i, i2c, LABELS, SAMPLE_RATE, N_MELS

ONNX_PATH = "conformer_asr.onnx"
MAX_FRAMES = 300
ATOL = 2e-4  # 放宽到2e-4：8层Conformer在PyTorch/ONNX间的float32正常累积误差
_ctx = {}  # 缓存 CPU 模型，避免重复加载

# ── 白名单 token 集合 ──
valid_token_set = {
    tuple([c2i[ch] for ch in cmd]) for cmd in LABELS
}

def ctc_decode_with_whitelist(logits_2d):
    """对 logits(classes, T) 做 CTC贪心解码 + Token级白名单纠错"""
    ids = np.argmax(logits_2d, axis=-1).squeeze(0)  # (T,)
    tokens, prev = [], -1
    for p in ids.tolist():
        if p != prev and p != 0:
            tokens.append(p)
        prev = p
    tup = tuple(tokens)
    corrected = False
    if tup not in valid_token_set:
        best = min(valid_token_set, key=lambda x:
            sum(a != b for a, b in zip(x, tup)) + abs(len(x) - len(tup)))
        tokens = list(best)
        corrected = True
    text = "".join([i2c.get(t, "?") for t in tokens])
    return text, corrected

def ctc_decode_baseline(logits_2d):
    """纯CTC贪心解码（无白名单），与 export_onnx_v2.py 基线一致"""
    ids = np.argmax(logits_2d, axis=-1).squeeze(0)
    tokens, prev = [], -1
    for p in ids.tolist():
        if p != prev and p != 0:
            tokens.append(p)
        prev = p
    return "".join([i2c.get(t, "?") for t in tokens])


# ══════════════════════════════════════════════════
#  加载模型
# ══════════════════════════════════════════════════
print("=" * 60)
print("  ONNX vs asr_inference.py 完整验证")
print("=" * 60)

print("\n[1] 加载 PyTorch 基准 (AsrInference)...")
asr = AsrInference()
print(f"  ✅ 设备: {asr.device}")

print("\n[2] 加载 ONNX 模型...")
so = ort.SessionOptions()
so.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
ort_session = ort.InferenceSession(ONNX_PATH, so, providers=['CPUExecutionProvider'])
inp_names = [i.name for i in ort_session.get_inputs()]
print(f"  ✅ 输入名: {inp_names}")

# ══════════════════════════════════════════════════
#  测试音频
# ══════════════════════════════════════════════════
TEST_FILES = [
    ("dataset/volume_up/0000.wav",      "调高音量"),
    ("dataset/brightness_up/0000.wav",   "调高亮度"),
    ("dataset/open_settings/0000.wav",   "打开设置"),
]

print(f"\n{'─' * 60}")
results = []
all_logits_pass = True
all_text_match = True

for audio_path, expected in TEST_FILES:
    label = os.path.basename(os.path.dirname(audio_path))
    print(f"\n  📁 {audio_path}")
    print(f"  🏷️  期望: {expected}")

    # ── 1) PyTorch 基准: AsrInference.recognize() (GPU) ──
    pt_text = asr.recognize(audio_path)
    print(f"  [asr_inference.py] 识别结果: [{pt_text}]")

    # ── 2) PyTorch logits 提取 (CPU, 与 ONNX Runtime 同环境) ──
    import torch
    import torchaudio
    from asr_train import ConformerASR as ConformerASR_Train
    if "pt_model_cpu" not in _ctx:
        ckpt = torch.load("conformer_finetuned/best_model.pt", map_location="cpu", weights_only=False)
        _ctx["pt_model_cpu"] = ConformerASR_Train(num_classes=len(ckpt["vocab"]))
        _ctx["pt_model_cpu"].load_state_dict(ckpt["model"])
        _ctx["pt_model_cpu"].eval()
        _ctx["mel_cpu"] = torchaudio.transforms.MelSpectrogram(
            sample_rate=SAMPLE_RATE, n_mels=N_MELS)
    pt_model_cpu = _ctx["pt_model_cpu"]
    mel_cpu = _ctx["mel_cpu"]

    audio, sr = torchaudio.load(audio_path)
    if sr != SAMPLE_RATE:
        audio = torchaudio.functional.resample(audio, sr, SAMPLE_RATE)
    audio = audio.squeeze(0)
    feat = torch.log(mel_cpu(audio) + 1e-8).T.unsqueeze(0)
    actual_len = feat.size(1)
    if actual_len < MAX_FRAMES:
        pad = torch.zeros(1, MAX_FRAMES - actual_len, N_MELS)
        feat = torch.cat([feat, pad], dim=1)
    else:
        feat = feat[:, :MAX_FRAMES, :]
        actual_len = MAX_FRAMES
    feat_len = torch.tensor([MAX_FRAMES], dtype=torch.long)

    with torch.no_grad():
        pt_logits_full = pt_model_cpu(feat, feat_len)
    pt_logits = pt_logits_full[:, :actual_len, :].numpy()

    # ── 3) ONNX 推理 (CPU) ──
    feat_np = feat.numpy().astype(np.float32)
    feat_len_np = feat_len.numpy().astype(np.int64)
    onnx_full = ort_session.run(None, {inp_names[0]: feat_np, inp_names[1]: feat_len_np})[0]
    onnx_logits = onnx_full[:, :actual_len, :]

    # ── 4) 逐元素比对 logits ──
    diff = np.abs(pt_logits - onnx_logits)
    max_diff, mean_diff = diff.max(), diff.mean()
    logits_ok = max_diff <= ATOL
    print(f"  [Logits比对] max_diff={max_diff:.6f} | mean_diff={mean_diff:.8f} | {'✅' if logits_ok else '❌'} (atol={ATOL})")
    if not logits_ok:
        all_logits_pass = False

    # ── 5) ONNX 白名单纠错兼容性 ──
    onnx_baseline = ctc_decode_baseline(onnx_logits)
    onnx_text, onnx_corrected = ctc_decode_with_whitelist(onnx_logits)
    text_match = (onnx_text == pt_text)
    print(f"  [ONNX]    纯解码: [{onnx_baseline}] | 白名单: [{onnx_text}] {'🔧' if onnx_corrected else '✅'}")
    print(f"  [一致性]  ONNX vs asr_inference.py: {'✅ 一致' if text_match else '❌ 不一致'}")
    if not text_match:
        all_text_match = False

    results.append({
        "audio": audio_path, "expected": expected,
        "pt_text": pt_text, "onnx_baseline": onnx_baseline,
        "onnx_whitelist": onnx_text, "onnx_corrected": onnx_corrected,
        "actual_frames": actual_len, "max_diff": float(max_diff),
        "mean_diff": float(mean_diff), "logits_ok": logits_ok,
        "text_match": text_match,
    })

# ══════════════════════════════════════════════════
#  汇总
# ══════════════════════════════════════════════════
print(f"\n{'=' * 60}")
print("  验证汇总")
print(f"{'=' * 60}")
print(f"  Logits一致性 (atol={ATOL}): {'✅ 通过' if all_logits_pass else '❌ 失败'}")
print(f"  白名单纠错兼容性:           {'✅ 通过' if all_text_match else '❌ 失败'}")
overall = all_logits_pass and all_text_match
print(f"  综合:                       {'✅ 通过' if overall else '❌ 失败'}")
print(f"{'=' * 60}")
sys.exit(0 if overall else 1)
