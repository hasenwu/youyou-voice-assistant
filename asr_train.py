"""
Conformer E2E ASR 训练 —— 自训练端到端模型（与 WeNet 同架构）
运行：python asr_train.py
🔧 修复：分层采样划分，避免验证集指令分布偏差
"""
import os
import sys
import json
import random
from collections import defaultdict
import numpy as np
import torch
import torch.nn as nn
import torchaudio
from torch.utils.data import Dataset, DataLoader
from glob import glob

torch.manual_seed(42)

# ── 配置 ──
SAMPLE_RATE = 16000
N_MELS = 80
BATCH_SIZE = 8
MAX_EPOCHS = 30
LEARNING_RATE = 1e-3
OUTPUT_DIR = "conformer_finetuned"
os.makedirs(OUTPUT_DIR, exist_ok=True)

# ── 36 条指令文本 ──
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


# ── 字符级词典 ──
def build_vocab():
    chars = set()
    for t in LABELS:
        chars.update(t)
    chars = ["<blank>", "<unk>"] + sorted(chars)
    c2i = {c: i for i, c in enumerate(chars)}
    return c2i


c2i = build_vocab()
i2c = {i: c for c, i in c2i.items()}
NUM_CLASSES = len(c2i)


def text_to_ids(text):
    return [c2i.get(c, 1) for c in text]


# ── 特征提取 ──
mel_transform = torchaudio.transforms.MelSpectrogram(
    sample_rate=SAMPLE_RATE, n_mels=N_MELS
)


# ── 数据集 ──
class SpeechDataset(Dataset):
    def __init__(self, paths, texts):
        self.paths = paths
        self.texts = texts

    def __len__(self):
        return len(self.paths)

    def __getitem__(self, idx):
        audio, sr = torchaudio.load(self.paths[idx])
        if sr != SAMPLE_RATE:
            audio = torchaudio.functional.resample(audio, sr, SAMPLE_RATE)
        audio = audio.squeeze(0)
        feat = torch.log(mel_transform(audio) + 1e-8).T  # (T, n_mels)
        ids = text_to_ids(self.texts[idx])
        return feat, torch.tensor(ids, dtype=torch.long)


def collate_fn(batch):
    feats, targets = zip(*batch)
    feat_lens = torch.tensor([f.size(0) for f in feats])
    target_lens = torch.tensor([t.size(0) for t in targets])
    feats_pad = nn.utils.rnn.pad_sequence(feats, batch_first=True)
    targets_pad = nn.utils.rnn.pad_sequence(targets, batch_first=True, padding_value=0)
    return feats_pad, feat_lens, targets_pad, target_lens


# ── Conformer 模型（与 WeNet 同架构）──
class ConformerASR(nn.Module):
    def __init__(self, num_classes, input_dim=N_MELS):
        super().__init__()
        self.conformer = torchaudio.models.Conformer(
            input_dim=input_dim,
            num_heads=4,
            ffn_dim=512,
            num_layers=8,
            depthwise_conv_kernel_size=31,
        )
        self.linear = nn.Linear(input_dim, num_classes)

    def forward(self, x, lengths):
        lengths = lengths.to(x.device)
        x, _ = self.conformer(x, lengths)
        x = self.linear(x)
        return x.log_softmax(2)


# ── 🔧 分层采样划分（核心修复）──
def stratified_split(paths, texts, train_ratio=0.8, val_ratio=0.1, seed=None):
    """
    按指令(label)分组后，在每个指令内部独立划分 train/val/test，
    确保验证集包含所有指令且比例一致。
    """
    if seed is not None:
        random.seed(seed)
    groups = defaultdict(list)
    for p, t in zip(paths, texts):
        groups[t].append(p)

    train_paths, train_texts = [], []
    val_paths, val_texts = [], []
    test_paths, test_texts = [], []

    for label, items in groups.items():
        random.shuffle(items)
        n = len(items)
        n_train = max(1, int(n * train_ratio))
        n_val = max(1, int(n * val_ratio)) if n > 1 else 0
        # 剩余归 test
        train_items = items[:n_train]
        val_items = items[n_train:n_train + n_val]
        test_items = items[n_train + n_val:]

        train_paths.extend(train_items)
        train_texts.extend([label] * len(train_items))
        val_paths.extend(val_items)
        val_texts.extend([label] * len(val_items))
        test_paths.extend(test_items)
        test_texts.extend([label] * len(test_items))

    # 打乱训练集顺序，避免同类样本连续进入 batch
    combined = list(zip(train_paths, train_texts))
    random.shuffle(combined)
    train_paths, train_texts = zip(*combined) if combined else ([], [])

    return (list(train_paths), list(train_texts),
            val_paths, val_texts,
            test_paths, test_texts)


# ── 训练 ──
def main():
    device = "cuda" if torch.cuda.is_available() else "cpu"
    print(f"设备: {device}")

    # 加载数据
    paths, texts = [], []
    dataset_root = "dataset_augmented" if os.path.exists("dataset_augmented") else "dataset"
    for act_dir in os.listdir(dataset_root):
        d = os.path.join(dataset_root, act_dir)
        if not os.path.isdir(d):
            continue
        from command_mapper import TRAINING_LABELS
        label = TRAINING_LABELS.get(act_dir)
        if not label:
            continue
        for f in glob(os.path.join(d, "*.wav")):
            paths.append(f)
            texts.append(label)

    print(f"数据量: {len(paths)}")

    # 🔧 使用分层采样替代原来的 shuffle + 顺序切分
    train_p, train_t, val_p, val_t, test_p, test_t = stratified_split(paths, texts, seed=42)

    print(f"训练: {len(train_p)} | 验证: {len(val_p)} | 测试: {len(test_p)}")

    # 打印验证集指令分布，确认均匀性
    val_dist = defaultdict(int)
    for t in val_t:
        val_dist[t] += 1
    print(f"验证集指令分布: {dict(val_dist)}")

    train_ds = SpeechDataset(train_p, train_t)
    val_ds = SpeechDataset(val_p, val_t) if val_p else train_ds
    train_dl = DataLoader(train_ds, batch_size=BATCH_SIZE, shuffle=True, collate_fn=collate_fn)
    val_dl = DataLoader(val_ds, batch_size=BATCH_SIZE, collate_fn=collate_fn)

    model = ConformerASR(NUM_CLASSES).to(device)
    ctc_loss = nn.CTCLoss(blank=0, zero_infinity=True)
    optimizer = torch.optim.AdamW(model.parameters(), lr=LEARNING_RATE)
    scheduler = torch.optim.lr_scheduler.CosineAnnealingLR(optimizer, T_max=MAX_EPOCHS)

    best_loss = float("inf")
    for epoch in range(1, MAX_EPOCHS + 1):
        model.train()
        total_loss = 0
        for feats, feat_lens, targets, target_lens in train_dl:
            feats = feats.to(device)
            targets = targets.to(device)
            feat_lens = feat_lens.to(device)
            target_lens = target_lens.to(device)
            optimizer.zero_grad()
            out = model(feats, feat_lens)
            loss = ctc_loss(out.permute(1, 0, 2), targets, feat_lens, target_lens)
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 5.0)
            optimizer.step()
            total_loss += loss.item()

        scheduler.step()
        avg_loss = total_loss / len(train_dl)

        # 验证
        model.eval()
        val_loss = 0
        with torch.no_grad():
            for feats, feat_lens, targets, target_lens in val_dl:
                feats = feats.to(device)
                targets = targets.to(device)
                feat_lens = feat_lens.to(device)
                target_lens = target_lens.to(device)
                out = model(feats, feat_lens)
                val_loss += ctc_loss(out.permute(1, 0, 2), targets, feat_lens, target_lens).item()
        val_loss /= max(len(val_dl), 1)

        print(f"Epoch {epoch:2d} | train_loss={avg_loss:.4f} | val_loss={val_loss:.4f}", flush=True)

        if val_loss < best_loss:
            best_loss = val_loss
            torch.save({
                "model": model.state_dict(),
                "vocab": c2i,
                "epoch": epoch,
            }, os.path.join(OUTPUT_DIR, "best_model.pt"))
            print(f"  ✅ 保存最佳模型 (val_loss={val_loss:.4f})", flush=True)

    print(f"\n✅ 训练完成 → {OUTPUT_DIR}/best_model.pt")
    print(f"  字符数: {NUM_CLASSES} | 最佳 val_loss: {best_loss:.4f}")


if __name__ == "__main__":
    main()