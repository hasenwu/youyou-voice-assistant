"""
=============================================================================
脚本名称: test_eval.py
功能描述: Conformer-CTC 语音指令识别模型 - 独立测试集评估脚本
=============================================================================

【核心作用】
    在训练意外中断或正常结束后，使用完全独立的测试集验证 best_model.pt
    的实际泛化能力，作为模型是否可部署的唯一判定标准。

【关键逻辑说明】
    1. CTC Greedy Decode + 白名单约束:
       字符级CTC模型的原始输出包含大量重复token和<blank>符。本脚本提供
       两种解码模式：纯净基线(仅去blank+去重) 和 白名单约束(额外做精确匹配
       +编辑距离回退)，均在纯token层面操作，避免字符串转换引入误差。

    2. 独立数据隔离:
       严格读取 stratified_split 划分出的测试集 (非训练/验证集)，避免
       数据泄露导致的准确率虚高。⚠️ 务必固定随机种子保证测试集一致性。

    3. 错误样本采样:
       自动收集并打印前10条预测错误样例，便于快速定位混淆指令对
       (如"打开相机"误识为"打开相册")，指导后续数据增强方向。

【使用前提】
    - 已通过完整性检查确认 best_model.pt 未损坏
    - 已确认 vocab 为字符级建模 (含 <blank> token)
    - 已将 VALID_COMMANDS 补全为完整的25条合法指令
    - 已固定 stratified_split 的随机种子

【结果判定标准】
    Test Acc >= 95%  → ✅ 模型可用，进入部署阶段
    Test Acc 85%-95% → ⚠️ 基本可用，建议分析混淆矩阵针对性优化
    Test Acc < 85%   → ❌ 疑似过拟合，回退早期checkpoint或加入早停重训

【运行方式】
    python test_eval.py
=============================================================================
"""
import os
from glob import glob
import torch
from torch.utils.data import DataLoader
# ⚠️ 请确保导入你训练时使用的 Dataset 和 collate_fn
from asr_train import SpeechDataset, collate_fn, ConformerASR, stratified_split
from command_mapper import TRAINING_LABELS

# ================= 配置区 =================
MODEL_PATH = "conformer_finetuned/best_model.pt"
DATASET_DIR = "dataset_augmented" if os.path.exists("dataset_augmented") else "dataset"
BATCH_SIZE = 16
DEVICE = "cuda" if torch.cuda.is_available() else "cpu"

# 完整的36条合法指令文本列表（与 TRAINING_LABELS 值完全一致）
VALID_COMMANDS = [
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

# 是否启用白名单后处理（None=两轮都跑，True/False=单轮）
USE_WHITELIST = None
# ==========================================


def ctc_greedy_decode(preds):
    """纯净基线CTC贪心解码：仅去blank(0) + 去连续重复，不做任何纠错"""
    decoded = []
    for pred in preds:
        tokens = []
        prev = -1
        for t in pred:
            if t != 0 and t != prev:  # 0 是 <blank>
                tokens.append(t.item())
            prev = t
        decoded.append(tokens)
    return decoded


def ctc_greedy_decode_with_whitelist(preds, valid_tokens_set):
    """
    CTC贪心解码 + 白名单约束（纯token操作，零字符串转换）
    如果解码结果不在合法指令集中，自动回退到编辑距离最近的合法指令
    """
    decoded = []
    for pred in preds:
        # 标准CTC去blank去重复
        tokens = []
        prev = -1
        for t in pred:
            if t != 0 and t != prev:
                tokens.append(t.item())
            prev = t

        tok_tuple = tuple(tokens)
        # 白名单精确匹配
        if tok_tuple in valid_tokens_set:
            decoded.append(tokens)
        else:
            # Token级别最小编辑距离回退
            best = min(
                valid_tokens_set,
                key=lambda x: sum(a != b for a, b in zip(x, tok_tuple)) + abs(len(x) - len(tok_tuple))
            )
            decoded.append(list(best))
    return decoded


def evaluate():
    # 1. 加载模型与词表
    ckpt = torch.load(MODEL_PATH, map_location=DEVICE, weights_only=False)
    c2i = ckpt["vocab"]
    i2c = {v: k for k, v in c2i.items()}

    model = ConformerASR(num_classes=len(c2i))
    model.load_state_dict(ckpt["model"])
    model.to(DEVICE)
    model.eval()

    # 2. 加载测试集
    paths, texts = [], []
    for act_dir in os.listdir(DATASET_DIR):
        d = os.path.join(DATASET_DIR, act_dir)
        if not os.path.isdir(d):
            continue
        label = TRAINING_LABELS.get(act_dir)
        if not label:
            continue
        for f in glob(os.path.join(d, "*.wav")):
            paths.append(f)
            texts.append(label)

    _, _, _, _, test_p, test_t = stratified_split(paths, texts, seed=42)
    test_ds = SpeechDataset(test_p, test_t)
    test_dl = DataLoader(test_ds, batch_size=BATCH_SIZE, collate_fn=collate_fn)
    print(f"[TEST] 测试集: {len(test_ds)} 条 | 设备: {DEVICE}")

    # 决定跑几轮
    modes = [(True, "白名单纠错"), (False, "纯净基线")] if USE_WHITELIST is None \
            else [(USE_WHITELIST, "白名单纠错" if USE_WHITELIST else "纯净基线")]

    results = {}
    for use_wl, tag in modes:
        valid_tokens_set = None
        if use_wl:
            valid_tokens_set = {tuple([c2i[ch] for ch in cmd]) for cmd in VALID_COMMANDS}

        correct, total = 0, 0
        error_cases = []

        with torch.no_grad():
            for feats, feat_lens, targets, target_lens in test_dl:
                feats = feats.to(DEVICE)
                feat_lens = feat_lens.to(DEVICE)
                logits = model(feats, feat_lens)
                pred_tokens = logits.argmax(dim=-1)

                if use_wl:
                    decoded_batch = ctc_greedy_decode_with_whitelist(pred_tokens.cpu(), valid_tokens_set)
                else:
                    decoded_batch = ctc_greedy_decode(pred_tokens.cpu())

                for dec_tok, tgt, tgt_len in zip(decoded_batch, targets, target_lens):
                    tgt_tok = tgt[:tgt_len].tolist()
                    total += 1
                    if dec_tok == tgt_tok:
                        correct += 1
                    else:
                        if len(error_cases) < 10:
                            pred_str = "".join([i2c.get(t, "?") for t in dec_tok])
                            true_str = "".join([i2c.get(t, "?") for t in tgt_tok])
                            error_cases.append(f"  预测: [{pred_str}] | 真实: [{true_str}]")

        acc = correct / total * 100
        results[tag] = (acc, correct, total, error_cases)

    # 输出
    for tag, (acc, correct, total, error_cases) in results.items():
        print(f"\n{'=' * 50}")
        print(f"[TEST] 测试集准确率 ({tag}): {acc:.2f}% ({correct}/{total})")
        print(f"{'=' * 50}")
        if error_cases:
            print("[ERROR] 部分错误样例:")
            for case in error_cases:
                print(case)

    if len(results) == 2:
        pure_acc = results["纯净基线"][0]
        wl_acc = results["白名单纠错"][0]
        gain = wl_acc - pure_acc
        print(f"\n{'─' * 50}")
        print(f"🔧 白名单贡献: +{gain:.2f}%  (纯净 {pure_acc:.2f}% → 纠错 {wl_acc:.2f}%)")
        print(f"{'─' * 50}")


if __name__ == "__main__":
    evaluate()