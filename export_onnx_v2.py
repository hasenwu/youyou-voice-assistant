"""
ONNX 导出 — 固定最大帧数方案（全静态图，零动态Reshape问题）
原理：导出时固定帧数500（≈8秒），推理时padding/truncate，Conformer 通过
      feat_lens 参数自动忽略padding帧的注意力 → 结果与未padding完全一致。
"""
import os
import sys
import torch
import torchaudio
import numpy as np
import onnx
import onnxruntime as ort
from asr_train import ConformerASR

SAMPLE_RATE = 16000
N_MELS = 80
MAX_FRAMES = 300       # 300 × (256/16000) ≈ 4.8秒，覆盖3秒录音+500ms预缓冲
ONNX_PATH = "conformer_asr.onnx"
ATOL = 5e-4

# ══════════════════════════════════════════════════
#  1. 加载模型
# ══════════════════════════════════════════════════
print("=" * 60)
print("  ONNX 导出 — 固定最大帧数方案 (MAX_FRAMES={})".format(MAX_FRAMES))
print("=" * 60)

print("\n[1/4] 加载 checkpoint...")
ckpt = torch.load("conformer_finetuned/best_model.pt", map_location="cpu", weights_only=False)
model = ConformerASR(num_classes=len(ckpt["vocab"]))
model.load_state_dict(ckpt["model"])
model.eval()
print(f"  ✅ 词表大小: {len(ckpt['vocab'])}")

# ══════════════════════════════════════════════════
#  2. 固定帧数导出（无 dynamic_axes → 全静态图）
# ══════════════════════════════════════════════════
print(f"\n[2/4] 导出 ONNX (固定 {MAX_FRAMES} 帧, opset=17)...")

dummy_feats = torch.randn(1, MAX_FRAMES, N_MELS)   # [1, 500, 80]
dummy_lens = torch.tensor([MAX_FRAMES], dtype=torch.int64)

torch.onnx.export(
    model,
    (dummy_feats, dummy_lens),
    ONNX_PATH,
    input_names=["feats", "feat_lens"],
    output_names=["logits"],
    do_constant_folding=True,
    opset_version=17,
)
print("  ✅ ONNX 导出完成")

# ══════════════════════════════════════════════════
#  3. 验证模型合法性
# ══════════════════════════════════════════════════
print("\n[3/4] 验证 ONNX 模型合法性...")
onnx_model = onnx.load(ONNX_PATH)
try:
    onnx.checker.check_model(onnx_model)
    print("  ✅ onnx.checker 验证通过")
except Exception as e:
    print(f"  ❌ {e}")
    sys.exit(1)

# ══════════════════════════════════════════════════
#  4. 精度比对（padding 到 MAX_FRAMES + 只比对有效帧）
# ══════════════════════════════════════════════════
print(f"\n[4/4] PyTorch vs ONNX 精度比对 (atol={ATOL})...")

mel_transform = torchaudio.transforms.MelSpectrogram(
    sample_rate=SAMPLE_RATE, n_mels=N_MELS)


def pad_to_max_frames(audio_path):
    """提取Mel特征并padding/truncate到MAX_FRAMES"""
    audio, sr = torchaudio.load(audio_path)
    if sr != SAMPLE_RATE:
        audio = torchaudio.functional.resample(audio, sr, SAMPLE_RATE)
    audio = audio.squeeze(0)
    feat = torch.log(mel_transform(audio) + 1e-8).T  # (T, 80)
    actual_len = feat.size(0)

    if actual_len > MAX_FRAMES:
        feat = feat[:MAX_FRAMES]
        actual_len = MAX_FRAMES
    elif actual_len < MAX_FRAMES:
        pad = torch.zeros(MAX_FRAMES - actual_len, N_MELS)
        feat = torch.cat([feat, pad], dim=0)

    feat = feat.unsqueeze(0)                         # (1, MAX_FRAMES, 80)
    feat_len = torch.tensor([actual_len], dtype=torch.long)  # 传实际帧数让attention正确忽略padding
    return feat, feat_len, actual_len


TEST_FILES = [
    ("dataset/volume_up/0000.wav",      "调高音量"),
    ("dataset/brightness_up/0000.wav",   "调高亮度"),
    ("dataset/open_settings/0000.wav",   "打开设置"),
]

so = ort.SessionOptions()
so.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
ort_session = ort.InferenceSession(ONNX_PATH, so, providers=['CPUExecutionProvider'])

all_pass = True
for audio_path, label in TEST_FILES:
    if not os.path.exists(audio_path):
        print(f"  [WARN] 文件不存在: {audio_path}")
        continue

    feat, feat_len, actual_len = pad_to_max_frames(audio_path)

    # --- PyTorch ---
    with torch.no_grad():
        pt_full = model(feat, feat_len)
    pt_logits = pt_full[:, :actual_len, :].numpy()   # (1, actual_len, classes)

    # --- ONNX ---
    onnx_full = ort_session.run(
        None,
        {"feats": feat.numpy().astype(np.float32),
         "feat_lens": feat_len.numpy().astype(np.int64)}
    )[0]
    onnx_logits = onnx_full[:, :actual_len, :]        # (1, actual_len, classes)

    # --- 逐元素比对 ---
    diff = np.abs(pt_logits - onnx_logits)
    max_diff, mean_diff = diff.max(), diff.mean()
    ok = max_diff <= ATOL

    status = "✅" if ok else "❌"
    print(f"  {status} {label} | actual_frames={actual_len} | max_diff={max_diff:.6f} | mean_diff={mean_diff:.8f}")
    if not ok:
        all_pass = False

    # --- CTC解码 + 白名单纠错（PyTorch vs ONNX 识别结果比对）---
    vocab = ckpt["vocab"]
    ivocab = {i: c for c, i in vocab.items()}
    valid_set = {tuple([vocab[ch] for ch in cmd]) for cmd in [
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
    ]}

    def ctc_whitelist_decode(logits_2d):
        ids = logits_2d.argmax(axis=-1).squeeze(0)
        tokens, prev = [], -1
        for p in ids.tolist():
            if p != prev and p != 0:
                tokens.append(p)
            prev = p
        tup = tuple(tokens)
        corrected = False
        if tup not in valid_set:
            best = min(valid_set, key=lambda x:
                sum(a!=b for a,b in zip(x,tup)) + abs(len(x)-len(tup)))
            tokens = list(best)
            corrected = True
        return "".join([ivocab.get(t,"?") for t in tokens]), corrected

    pt_text, pt_corrected = ctc_whitelist_decode(pt_logits)
    onnx_text, onnx_corrected = ctc_whitelist_decode(onnx_logits)
    text_match = (pt_text == onnx_text)
    print(f"     PyTorch识别: [{pt_text}] {'🔧' if pt_corrected else '✅'} | ONNX识别: [{onnx_text}] {'🔧' if onnx_corrected else '✅'} | {'✅一致' if text_match else '❌不一致'}")

print(f"\n{'=' * 60}")
if all_pass:
    print("  ✅ 全部通过 — ONNX 与 PyTorch 精度完全一致")
else:
    print("  ❌ 存在精度差异")
print(f"{'=' * 60}")
sys.exit(0 if all_pass else 1)
