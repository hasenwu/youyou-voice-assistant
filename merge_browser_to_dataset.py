"""将浏览器批量测试录音加入训练集

用法：
1. 先在浏览器跑完批量测试（36条）
2. 运行本脚本：python merge_browser_to_dataset.py
3. 脚本会读取 asr_test_log.jsonl，将所有录音复制到对应 dataset/<action_id>/ 目录

注意：
- 所有录音都加入（不管识别对错），因为音频本身是正确的浏览器域样本
- 标签以 expected 字段为准（用户说的指令）
"""
import json
import os
import shutil

PROJECT_ROOT = os.path.dirname(os.path.abspath(__file__))
LOG_PATH = os.path.join(PROJECT_ROOT, "asr_test_log.jsonl")
REC_DIR = os.path.join(PROJECT_ROOT, "asr_test_recordings")
DATASET_DIR = os.path.join(PROJECT_ROOT, "dataset")

# 中文标签 → 英文 action_id（即 dataset 子目录名）
LABEL_TO_ACTION = {
    "锁屏": "lock_screen", "亮屏": "unlock_screen",
    "返回主页": "go_home", "返回": "go_back",
    "静音": "mute", "取消静音": "unmute",
    "调高亮度": "brightness_up", "调低亮度": "brightness_down",
    "调高音量": "volume_up", "调低音量": "volume_down",
    "打开蓝牙": "open_bluetooth", "关闭蓝牙": "close_bluetooth", "蓝牙": "toggle_bluetooth",
    "打开护眼模式": "open_eye_care", "关闭护眼模式": "close_eye_care", "护眼模式": "toggle_eye_care",
    "打开夜间模式": "open_night_mode", "关闭夜间模式": "close_night_mode", "夜间模式": "toggle_night_mode",
    "打开哔哩哔哩": "open_bilibili", "打开QQ": "open_qq", "打开酷狗": "open_kugou",
    "打开相机": "open_camera", "打开设置": "open_settings", "打开控制中心": "open_control_center",
    "上滑": "swipe_up", "下滑": "swipe_down", "左滑": "swipe_left", "右滑": "swipe_right",
    "播放": "media_play", "暂停": "media_pause",
    "下一首": "media_next", "上一首": "media_previous",
    "拍照": "camera_shoot",
    "你好优优": "wake_youyou", "嘿优优": "wake_heyyou",
}


def main():
    if not os.path.exists(LOG_PATH):
        print(f"[ERROR] 日志文件不存在: {LOG_PATH}")
        print("请先在浏览器中跑完批量测试")
        return

    # 读取日志
    entries = []
    with open(LOG_PATH, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                entries.append(json.loads(line))

    print(f"[INFO] 读取到 {len(entries)} 条测试记录")

    copied = 0
    skipped = 0
    errors = 0
    per_label = {}

    for entry in entries:
        expected = entry.get("expected", "")
        rec_file = entry.get("rec_file", "")

        if not expected or not rec_file:
            skipped += 1
            continue

        action_id = LABEL_TO_ACTION.get(expected)
        if not action_id:
            print(f"[WARN] 未知标签: {expected}")
            skipped += 1
            continue

        src = os.path.join(REC_DIR, rec_file)
        dst_dir = os.path.join(DATASET_DIR, action_id)
        if not os.path.exists(dst_dir):
            print(f"[WARN] 目录不存在: {dst_dir}")
            skipped += 1
            continue

        # 检查是否已有同名文件
        dst = os.path.join(dst_dir, rec_file)
        if os.path.exists(dst):
            skipped += 1
            continue

        # 统计该标签当前数量，生成递增编号
        existing = len([f for f in os.listdir(dst_dir) if f.endswith('.wav')])
        # 用新命名：browser_<序号>.wav 避免与原始文件混淆
        new_name = f"browser_{existing:03d}.wav"
        dst = os.path.join(dst_dir, new_name)

        try:
            shutil.copy2(src, dst)
            copied += 1
            per_label[action_id] = per_label.get(action_id, 0) + 1
        except Exception as e:
            print(f"[ERROR] 复制失败: {rec_file} -> {e}")
            errors += 1

    print(f"\n[DONE] 复制完成: {copied} 条加入训练集")
    print(f"[SKIP] 跳过: {skipped} 条")
    if errors:
        print(f"[ERROR] 失败: {errors} 条")

    # 打印分布
    if per_label:
        print(f"\n[STATS] 新增分布:")
        for label, count in sorted(per_label.items()):
            total = len([f for f in os.listdir(os.path.join(DATASET_DIR, label)) if f.endswith('.wav')])
            print(f"  {label:25s}  +{count}  (总计 {total})")

    # 重新生成 data.list
    regenerate_data_list()


def regenerate_data_list():
    """重新扫描 dataset/ 目录，生成 data.list"""
    list_path = os.path.join(DATASET_DIR, "data.list")
    total = 0

    # 读取 TRAINING_LABELS 获取 action_id → label 映射
    from command_mapper import TRAINING_LABELS

    with open(list_path, "w", encoding="utf-8") as f:
        for action_id in sorted(TRAINING_LABELS.keys()):
            label = TRAINING_LABELS[action_id]
            action_dir = os.path.join(DATASET_DIR, action_id)
            if not os.path.isdir(action_dir):
                continue
            wavs = sorted([w for w in os.listdir(action_dir) if w.endswith('.wav')])
            for wav in wavs:
                wav_path = os.path.join(action_dir, wav)
                key = f"{action_id}_{os.path.splitext(wav)[0]}"
                entry = {"key": key, "wav": wav_path, "txt": label}
                f.write(json.dumps(entry, ensure_ascii=False) + "\n")
                total += 1

    print(f"\n[LIST] data.list 已重新生成: {total} 条")


if __name__ == "__main__":
    main()
