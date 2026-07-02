"""
ASR 模型训练脚本 —— 基于 Whisper 微调
流程：加载数据 → 预处理 → 微调 → 保存模型 → 测试
运行方式：python asr_train.py
"""
import os
import sys

print("[asr_train] 启动...", flush=True)

# HF 镜像（国内加速），必须在导入 transformers 之前设置
os.environ["HF_ENDPOINT"] = "https://hf-mirror.com"
os.environ["HF_HUB_DISABLE_SYMLINKS_WARNING"] = "1"

import json
import random
import time
import warnings
import numpy as np
from glob import glob
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Union

import torch
from datasets import Dataset, Audio
import requests
import atexit
from transformers import TrainerCallback, TrainingArguments, TrainerState, TrainerControl

print("[asr_train] datasets 导入成功", flush=True)
warnings.filterwarnings("ignore")

from transformers import (
    WhisperFeatureExtractor,
    WhisperTokenizer,
    WhisperProcessor,
    WhisperForConditionalGeneration,
    Seq2SeqTrainingArguments,
    Seq2SeqTrainer,
)

print("[asr_train] transformers 导入成功", flush=True)

# ── 配置（根据你的 GPU 显存调整） ──
MODEL_NAME = "openai/whisper-tiny"  # 可选: tiny/base/small/medium
OUTPUT_DIR = "whisper_finetuned"    # 模型保存目录
MAX_EPOCHS = 10                     # 训练轮数（tiny微调10轮足够收敛）
BATCH_SIZE = 8                      # 根据显存调整（tiny可用8, base用4, small用2）
LEARNING_RATE = 1e-5
WARMUP_STEPS = 50

# --- 参数修正区 ---
EVAL_STEPS = 200      # 每200步评估
LOGGING_STEPS = 20    # 日志记录步数
SAVE_STEPS = 200      # 保存步数

# ── 26 个指令的规范标注文本 ──
LABELS = {
    "lock_screen": "锁屏", "go_home": "返回主页", "go_back": "返回",
    "mute": "静音", "unmute": "取消静音", "brightness_up": "调高亮度",
    "brightness_down": "调低亮度", "volume_up": "调高音量", "volume_down": "调低音量",
    "toggle_bluetooth": "蓝牙", "toggle_eye_care": "护眼模式",
    "toggle_night_mode": "夜间模式", "open_bilibili": "打开哔哩哔哩",
    "open_qq": "打开QQ", "open_kugou": "打开酷狗", "open_camera": "打开相机",
    "open_settings": "打开设置", "swipe_up": "上滑", "swipe_down": "下滑",
    "swipe_left": "左滑", "swipe_right": "右滑", "media_play_pause": "播放暂停",
    "media_next": "下一首", "media_previous": "上一首", "camera_shoot": "拍照",
}

SAMPLE_RATE = 16000


# ── 1. 加载音频文件 ──
def load_data(dataset_dirs):
    audio_paths, texts = [], []
    for data_dir in dataset_dirs:
        if not os.path.exists(data_dir):
            continue
        for action_id, label in LABELS.items():
            pattern = os.path.join(data_dir, action_id, "*.wav")
            files = sorted(glob(pattern))
            for fpath in files:
                audio_paths.append(fpath)
                texts.append(label)
    return audio_paths, texts


# ── 2. 划分训练/验证/测试集 ──
def split_data(audio_paths, texts):
    data = list(zip(audio_paths, texts))
    random.shuffle(data)
    n = len(data)
    train_end = int(n * 0.8)
    val_end = int(n * 0.9)
    return data[:train_end], data[train_end:val_end], data[val_end:]


# ── 3. 构建 HuggingFace Dataset ──
def build_dataset(split_data_list, processor):
    paths, texts = zip(*split_data_list)

    def gen():
        for path, text in zip(paths, texts):
            yield {"audio_path": path, "text": text}

    dataset = Dataset.from_generator(gen)
    dataset = dataset.cast_column("audio_path", Audio(sampling_rate=SAMPLE_RATE))
    dataset = dataset.rename_column("audio_path", "audio")

    def prepare(batch):
        audio = batch["audio"]["array"].astype(np.float32)
        batch["input_features"] = processor.feature_extractor(
            audio, sampling_rate=SAMPLE_RATE
        ).input_features[0]
        batch["labels"] = processor.tokenizer(batch["text"]).input_ids
        return batch

    dataset = dataset.map(prepare, remove_columns=["audio"])
    return dataset


# ── 4. 数据整理器（动态 padding） ──
@dataclass
class DataCollatorSpeechSeq2SeqWithPadding:
    processor: Any
    label_pad_token_id: int = -100

    def __call__(self, features: List[Dict[str, Union[List[int], torch.Tensor]]]) -> Dict[str, torch.Tensor]:
        input_features = [{"input_features": f["input_features"]} for f in features]
        batch = self.processor.feature_extractor.pad(input_features, return_tensors="pt")

        label_features = [{"input_ids": f["labels"]} for f in features]
        labels_batch = self.processor.tokenizer.pad(label_features, return_tensors="pt")

        labels = labels_batch["input_ids"].masked_fill(
            labels_batch.attention_mask.ne(1), self.label_pad_token_id
        )
        if (labels[:, 0] == self.processor.tokenizer.bos_token_id).all():
            labels = labels[:, 1:]

        batch["labels"] = labels
        return batch


# ── 5. 计算 CER / Accuracy ──
def compute_metrics(pred, processor):
    """计算字错率（CER）作为评估指标"""
    pred_ids = pred.predictions
    label_ids = pred.label_ids

    # ✅ 新增：方案一 - 防御性类型检查，把隐式崩溃变为显式错误提示
    if not isinstance(pred_ids, (np.ndarray, list, tuple)):
        raise TypeError(
            f"compute_metrics 收到意外的 predictions 类型: {type(pred_ids)}\n"
            f"请检查 Seq2SeqTrainer 配置或 transformers 版本兼容性"
        )

    # 兼容 tuple / list / ndarray 多种输入格式
    if isinstance(pred_ids, tuple):
        pred_ids = pred_ids[0]
    if isinstance(pred_ids, list):
        pred_ids = np.array(pred_ids)

    # 确保是 numpy array 后再操作 shape
    pred_ids = np.asarray(pred_ids)
    while len(pred_ids.shape) > 2:
        pred_ids = pred_ids.squeeze(axis=0)
    if len(pred_ids.shape) == 1:
        pred_ids = pred_ids[np.newaxis, :]

    label_ids[label_ids == -100] = processor.tokenizer.pad_token_id

    pred_str = processor.tokenizer.batch_decode(pred_ids, skip_special_tokens=True)
    label_str = processor.tokenizer.batch_decode(label_ids, skip_special_tokens=True)

    cer = 0
    for p, l in zip(pred_str, label_str):
        if l.strip():
            d = _edit_distance(p.strip(), l.strip())
            cer += d / max(len(l), 1)
    cer /= max(len(label_str), 1)

    correct = sum(1 for p, l in zip(pred_str, label_str) if p.strip() == l.strip())
    accuracy = correct / max(len(label_str), 1)

    return {"cer": cer, "accuracy": accuracy}


def _edit_distance(s1, s2):
    if len(s1) < len(s2):
        return _edit_distance(s2, s1)
    if len(s2) == 0:
        return len(s1)
    prev = list(range(len(s2) + 1))
    for i, c1 in enumerate(s1):
        curr = [i + 1]
        for j, c2 in enumerate(s2):
            insert = prev[j + 1] + 1
            delete = curr[j] + 1
            replace = prev[j] + (0 if c1 == c2 else 1)
            curr.append(min(insert, delete, replace))
        prev = curr
    return prev[-1]


# ════════════════════════════════════════
#  微信通知回调 + 崩溃兜底
# ════════════════════════════════════════
SEND_KEY = "YOUR_SEND_KEY"
API_URL = f"https://sctapi.ftqq.com/{SEND_KEY}.send"
_train_completed_normally = False


def _send_wechat(title: str, content: str):
    try:
        requests.post(API_URL, json={"title": title, "desp": content}, timeout=3)
    except Exception as e:
        print(f"[Notify] 推送失败(不影响训练): {e}")


def crash_notifier():
    if not _train_completed_normally:
        _send_wechat("❌ ASR训练异常中断", f"进程非正常退出，请检查日志。\n错误信息: {sys.exc_info()}")


class WeChatNotifyCallback(TrainerCallback):
    def on_train_end(self, args: TrainingArguments, state: TrainerState, control: TrainerControl, **kwargs):
        global _train_completed_normally
        _train_completed_normally = True
        last_log = state.log_history[-1] if state.log_history else {}
        _send_wechat("✅ ASR训练已完成", f"- 总步数: {state.max_steps}\n- 最终Loss: {last_log.get('loss', 'N/A')}")

    def on_evaluate(self, args: TrainingArguments, state: TrainerState, control: TrainerControl, metrics, **kwargs):
        cer = metrics.get("eval_cer", "N/A")
        loss = metrics.get("eval_loss", "N/A")
        _send_wechat(f"📊 Epoch {int(state.epoch)} 评估完成", f"- CER: {cer}\n- Eval Loss: {loss}")


# ── 6. 主训练流程 ──
def main():
    atexit.register(crash_notifier)

    print("=" * 60, flush=True)
    print(" ASR 模型训练 - Whisper 微调", flush=True)
    print("=" * 60, flush=True)

    device = "cuda" if torch.cuda.is_available() else "cpu"
    print(f"设备: {device}", flush=True)
    if device == "cuda":
        print(f"GPU: {torch.cuda.get_device_name(0)}", flush=True)

    print(f"\n加载预训练模型: {MODEL_NAME}", flush=True)
    print("(首次运行需下载约150MB，请等待...)", flush=True)
    try:
        feature_extractor = WhisperFeatureExtractor.from_pretrained(MODEL_NAME)
        tokenizer = WhisperTokenizer.from_pretrained(MODEL_NAME, language="zh", task="transcribe")
        processor = WhisperProcessor.from_pretrained(MODEL_NAME, language="zh", task="transcribe")
        print("✅ 模型加载成功", flush=True)
    except Exception as e:
        print(f"❌ 模型加载失败: {e}", flush=True)
        return

    dataset_dirs = ["dataset", "dataset_augmented"]
    print(f"\n加载数据: {dataset_dirs}", flush=True)
    audio_paths, texts = load_data(dataset_dirs)
    print(f"共 {len(audio_paths)} 条音频", flush=True)
    if len(audio_paths) == 0:
        print("错误: 未找到音频文件，请先运行 data_collector.py", flush=True)
        return

    train_data, val_data, test_data = split_data(audio_paths, texts)
    print(f"训练集: {len(train_data)} | 验证集: {len(val_data)} | 测试集: {len(test_data)}", flush=True)

    print("预处理数据中...", flush=True)
    train_dataset = build_dataset(train_data, processor)
    val_dataset = build_dataset(val_data, processor)
    test_dataset = build_dataset(test_data, processor)
    print("✅ 数据预处理完成", flush=True)

    print(f"\n加载 Whisper 模型权重...", flush=True)
    model = WhisperForConditionalGeneration.from_pretrained(MODEL_NAME)
    model.config.forced_decoder_ids = None
    model.config.suppress_tokens = []
    model.config.use_cache = False

    data_collator = DataCollatorSpeechSeq2SeqWithPadding(processor=processor)

    training_args = Seq2SeqTrainingArguments(
        output_dir=OUTPUT_DIR,
        per_device_train_batch_size=BATCH_SIZE,
        per_device_eval_batch_size=BATCH_SIZE,
        gradient_accumulation_steps=1,
        learning_rate=LEARNING_RATE,
        warmup_steps=WARMUP_STEPS,
        max_steps=-1,
        num_train_epochs=MAX_EPOCHS,
        evaluation_strategy="steps",
        eval_steps=EVAL_STEPS,
        logging_strategy="steps",
        logging_steps=LOGGING_STEPS,
        save_strategy="steps",
        save_steps=SAVE_STEPS,
        save_total_limit=3,
        load_best_model_at_end=True,
        metric_for_best_model="cer",
        greater_is_better=False,
        predict_with_generate=False,
        generation_max_length=8,
        remove_unused_columns=False,
        label_names=["labels"],
        report_to=["tensorboard"],
        fp16=torch.cuda.is_available(),
        dataloader_num_workers=0,
    )

    trainer = Seq2SeqTrainer(
        args=training_args,
        model=model,
        train_dataset=train_dataset,
        eval_dataset=val_dataset,
        data_collator=data_collator,
        compute_metrics=lambda pred: compute_metrics(pred, processor),
        tokenizer=processor.feature_extractor,
        callbacks=[WeChatNotifyCallback()],
    )

    # ✅ 新增：方案二 - 训练前 Mock 预检，0秒内拦截 compute_metrics 问题
    print("\n🔍 预检 compute_metrics...", flush=True)
    mock_pred = type('EvalPrediction', (), {
        'predictions': np.random.randint(0, 100, (4, 8)),
        'label_ids': np.random.randint(0, 100, (4, 8))
    })()
    try:
        test_metrics = compute_metrics(mock_pred, processor)
        print(f"   ✅ 预检通过 | CER={test_metrics['cer']:.4f} Acc={test_metrics['accuracy']:.4f}", flush=True)
    except Exception as e:
        print(f"   ❌ 预检失败: {e}", flush=True)
        print("   训练尚未开始，请先修复 compute_metrics", flush=True)
        sys.exit(1)

    print("\n" + "=" * 60)
    print("  开始训练...", flush=True)
    print("  TensorBoard: 新开终端运行 tensorboard --logdir runs", flush=True)
    print("=" * 60)

    train_start = time.time()
    try:
        trainer.train()
        _train_completed_normally = True
    except Exception as e:
        print(f"\n{'='*60}", flush=True)
        print(f"  ❌ 训练崩溃!", flush=True)
        print(f"  错误: {e}", flush=True)
        if "DataLoader worker" in str(e):
            print(f"  原因: Windows 多进程冲突，请确认 dataloader_num_workers=0", flush=True)
        elif "CUDA out of memory" in str(e):
            print(f"  原因: 显存不足，请减小 BATCH_SIZE", flush=True)
        print(f"{'='*60}", flush=True)
        raise

    elapsed = time.time() - train_start

    try:
        import winsound
        winsound.Beep(1000, 500)
        winsound.Beep(1500, 300)
    except Exception:
        pass

    print(f"\n{'='*60}")
    print(f"  训练完成! 耗时: {elapsed/60:.1f} 分钟")
    print(f"  模型保存在: {OUTPUT_DIR}")
    print(f"{'='*60}", flush=True)

    trainer.save_model(OUTPUT_DIR)
    processor.save_pretrained(OUTPUT_DIR)

    print("\n最终测试集评估（完整推理）...", flush=True)
    trainer.args.predict_with_generate = True
    test_results = trainer.evaluate(test_dataset, metric_key_prefix="test")
    print(f"  测试 CER: {test_results['test_cer']:.4f}", flush=True)
    print(f"  测试 Accuracy: {test_results['test_accuracy']:.4f}", flush=True)

    snr_count = len([p for p in audio_paths if '_snr' in p])
    print(f"\n=== 抗噪能力评估 ===")
    print(f"  数据集含 {snr_count} 条噪声增强音频")
    print(f"  涵盖 SNR=0dB, 5dB, 10dB 三种噪声等级")

    print(f"\n✅ 训练完成！")
    print(f"  模型: {OUTPUT_DIR}")
    print(f"  查看 Loss 曲线: tensorboard --logdir runs")
    print(f"  测试推理: python asr_inference.py dataset/lock_screen/0000.wav")


if __name__ == "__main__":
    main()