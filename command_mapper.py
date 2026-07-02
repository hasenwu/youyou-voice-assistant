"""
命令映射模块：别名匹配 + 编辑距离模糊匹配 + 唤醒词检测
"""

import random


# ── 唤醒词配置 ──
WAKE_WORDS = [
    "优优", "你好优优", "嘿优优", "uu", "hey uu", "hello uu"
]

WAKE_RESPONSES = [
    "你好，我是优优！",
    "在！",
    "你好，有何吩咐？",
    "干哈！",
    "我的老天奶，请问有什么可以帮到你的？",
    "你是在叫我吗？"
]

# ── 指令别名映射表 (动作ID → 可识别的话术列表) ──
COMMAND_ALIASES = {
    # ── 锁屏/亮屏/主页/返回/静音 ──
    "lock_screen": [
        "锁屏", "关闭屏幕", "息屏", "锁定屏幕", "锁住屏幕"
    ],
    "unlock_screen": [
        "亮屏", "解锁", "点亮屏幕", "唤醒屏幕", "开屏"
    ],
    "go_home": [
        "返回主页", "回到主页", "返回桌面", "回到桌面", "主屏幕",
        "返回主屏幕", "桌面", "回主页", "回桌面", "去主屏幕", "主页"
    ],
    "go_back": [
        "返回", "回退", "返回上一页", "上一页", "后退"
    ],
    "mute": [
        "静音", "关闭声音", "静音模式"
    ],
    "unmute": [
        "取消静音", "打开声音", "恢复声音", "解除静音", "关闭静音"
    ],
    # ── 亮度 ──
    "brightness_up": [
        "调高亮度", "亮一点", "屏幕亮一点", "太暗了", "亮度高一点",
        "屏幕太暗了", "亮度提高", "亮一些", "调亮屏幕", "增加亮度"
    ],
    "brightness_down": [
        "调低亮度", "暗一点", "太亮了", "屏幕暗一点", "亮度低一点",
        "屏幕太亮了", "刺眼", "太刺眼", "调暗屏幕", "减少亮度", "亮度降低"
    ],
    # ── 音量 ──
    "volume_up": [
        "调高音量", "声音大一点", "声音太小了", "大声一点",
        "太小声了", "音量提高", "增加音量", "声音调高"
    ],
    "volume_down": [
        "调低音量", "声音小一点", "太吵了", "小声一点",
        "音量降低", "减少音量", "声音调低", "吵死了"
    ],
    # ── 快捷开关（方向性） ──
    "toggle_bluetooth": [
        "蓝牙", "蓝牙开关", "开关蓝牙"
    ],
    "open_bluetooth": [
        "打开蓝牙", "开启蓝牙", "开蓝牙", "启动蓝牙"
    ],
    "close_bluetooth": [
        "关闭蓝牙", "关蓝牙", "关掉蓝牙", "停用蓝牙"
    ],
    "toggle_eye_care": [
        "护眼模式", "护眼", "护眼开关"
    ],
    "open_eye_care": [
        "打开护眼", "开启护眼", "打开护眼模式", "开启护眼模式"
    ],
    "close_eye_care": [
        "关闭护眼", "关掉护眼", "关闭护眼模式", "关掉护眼模式"
    ],
    "toggle_night_mode": [
        "夜间模式", "深色模式", "暗黑模式"
    ],
    "open_night_mode": [
        "打开夜间", "开启夜间", "打开夜间模式", "开启夜间模式",
        "打开深色模式", "打开暗黑模式"
    ],
    "close_night_mode": [
        "关闭夜间", "关掉夜间", "关闭夜间模式", "关掉夜间模式",
        "关闭深色模式", "关闭暗黑模式"
    ],
    # ── 打开App/面板 ──
    "open_bilibili": [
        "打开哔哩哔哩", "打开b站", "b站", "我要看视频", "看番", "哔哩哔哩"
    ],
    "open_qq": [
        "打开qq", "qq", "打开聊天", "聊天"
    ],
    "open_kugou": [
        "打开酷狗", "酷狗音乐", "播放音乐", "我想听歌", "听歌",
        "放音乐", "酷狗", "放首歌", "听音乐"
    ],
    "open_camera": [
        "打开相机", "相机", "打开摄像头"
    ],
    "open_settings": [
        "打开设置", "系统设置", "设置", "打开系统设置"
    ],
    "open_control_center": [
        "打开控制中心", "控制中心", "快捷面板", "下拉面板", "打开快捷面板"
    ],
    # ── 滑动 ──
    "swipe_up": [
        "上滑", "向上滑", "往上滑", "向上滑动", "往上滑动",
        "滑上去", "上翻"
    ],
    "swipe_down": [
        "下滑", "向下滑", "往下滑", "向下滑动", "往下滑动",
        "滑下来", "下翻"
    ],
    "swipe_left": [
        "左滑", "向左滑", "往左滑", "向左滑动", "往左滑动",
        "滑左边", "左翻"
    ],
    "swipe_right": [
        "右滑", "向右滑", "往右滑", "向右滑动", "往右滑动",
        "滑右边", "右翻"
    ],
    # ── 媒体控制（播放/暂停已拆分） ──
    "media_play": [
        "播放", "继续播放", "开始播放", "播一下", "放一下"
    ],
    "media_pause": [
        "暂停", "暂停播放", "停一下", "暂停一下"
    ],
    "media_next": [
        "下一首", "下一曲", "切歌", "下一个",
        "换一首", "跳下一首", "跳过", "下一首歌"
    ],
    "media_previous": [
        "上一首", "上一曲", "上一个", "前一首",
        "上一首歌", "回上一首", "回播", "倒回去"
    ],
    # ── 相机拍摄 ──
    "camera_shoot": [
        "拍一张", "照相", "拍照", "咔嚓", "按快门",
        "拍一下", "拍摄", "拍照片", "拍个照", "拍一张照片"
    ],
    # ── 唤醒词 ──
    "wake_youyou": [
        "你好优优", "hi优优", "hey优优", "优优你好"
    ],
    "wake_heyyou": [
        "嘿优优", "嗨优优", "hello优优"
    ],
}

# ── 动作到执行类别映射 ──
ACTION_CATEGORY = {
    "lock_screen": "adb_keyevent",
    "unlock_screen": "adb_keyevent",
    "go_home": "adb_keyevent",
    "go_back": "adb_keyevent",
    "mute": "adb_keyevent",
    "unmute": "adb_keyevent",
    "brightness_up": "brightness",
    "brightness_down": "brightness",
    "volume_up": "volume",
    "volume_down": "volume",
    "toggle_bluetooth": "toggle",
    "open_bluetooth": "toggle",
    "close_bluetooth": "toggle",
    "toggle_eye_care": "toggle",
    "open_eye_care": "toggle",
    "close_eye_care": "toggle",
    "toggle_night_mode": "toggle",
    "open_night_mode": "toggle",
    "close_night_mode": "toggle",
    "open_bilibili": "app",
    "open_qq": "app",
    "open_kugou": "app",
    "open_camera": "app",
    "open_settings": "app",
    "open_control_center": "adb_keyevent",
    "swipe_up": "swipe",
    "swipe_down": "swipe",
    "swipe_left": "swipe",
    "swipe_right": "swipe",
    "media_play": "media",
    "media_pause": "media",
    "media_next": "media",
    "media_previous": "media",
    "camera_shoot": "camera",
    "wake_youyou": "none",
    "wake_heyyou": "none",
}

# ── 用于数据采集的标注文本列表 (每个action取第一个别名作为标注) ──
TRAINING_LABELS = {
    # ── 屏幕控制 ──
    "lock_screen": "锁屏",
    "unlock_screen": "亮屏",
    "go_home": "返回主页",
    "go_back": "返回",
    # ── 声音 ──
    "mute": "静音",
    "unmute": "取消静音",
    # ── 亮度 ──
    "brightness_up": "调高亮度",
    "brightness_down": "调低亮度",
    # ── 音量 ──
    "volume_up": "调高音量",
    "volume_down": "调低音量",
    # ── 快捷开关（方向性） ──
    "open_bluetooth": "打开蓝牙",
    "close_bluetooth": "关闭蓝牙",
    "toggle_bluetooth": "蓝牙",
    "open_eye_care": "打开护眼模式",
    "close_eye_care": "关闭护眼模式",
    "toggle_eye_care": "护眼模式",
    "open_night_mode": "打开夜间模式",
    "close_night_mode": "关闭夜间模式",
    "toggle_night_mode": "夜间模式",
    # ── 打开App/面板 ──
    "open_bilibili": "打开哔哩哔哩",
    "open_qq": "打开QQ",
    "open_kugou": "打开酷狗",
    "open_camera": "打开相机",
    "open_settings": "打开设置",
    "open_control_center": "打开控制中心",
    # ── 滑动 ──
    "swipe_up": "上滑",
    "swipe_down": "下滑",
    "swipe_left": "左滑",
    "swipe_right": "右滑",
    # ── 媒体控制 ──
    "media_play": "播放",
    "media_pause": "暂停",
    "media_next": "下一首",
    "media_previous": "上一首",
    # ── 相机 ──
    "camera_shoot": "拍照",
    # ── 唤醒词 ──
    "wake_youyou": "你好优优",
    "wake_heyyou": "嘿优优",
}


def edit_distance(s1, s2):
    """Levenshtein 编辑距离"""
    if len(s1) < len(s2):
        return edit_distance(s2, s1)
    if len(s2) == 0:
        return len(s1)
    prev_row = list(range(len(s2) + 1))
    for i, c1 in enumerate(s1):
        curr_row = [i + 1]
        for j, c2 in enumerate(s2):
            insert = prev_row[j + 1] + 1
            delete = curr_row[j] + 1
            replace = prev_row[j] + (0 if c1 == c2 else 1)
            curr_row.append(min(insert, delete, replace))
        prev_row = curr_row
    return prev_row[-1]


def match_command(text):
    """
    将ASR输出的文本匹配到命令动作ID。
    返回: (action_id, matched_alias, confidence) 或 None
    """
    text = text.strip().lower()
    if not text:
        return None

    best_exact = None          # (action_id, matched_alias, alias_len)
    best_distance = float('inf')
    best_fuzzy = None

    for action_id, aliases in COMMAND_ALIASES.items():
        for alias in aliases:
            # 精确全等匹配 → 直接返回（优先级最高）
            if text == alias:
                return (action_id, alias, 1.0)
            # 包含匹配：选最长alias（更精确）
            if alias in text or text in alias:
                if best_exact is None or len(alias) > best_exact[2]:
                    best_exact = (action_id, alias, len(alias))
            # 编辑距离模糊匹配
            else:
                d = edit_distance(text, alias)
                max_len = max(len(text), len(alias))
                normalized_dist = d / max_len if max_len > 0 else 1.0
                if normalized_dist < best_distance:
                    best_distance = normalized_dist
                    best_fuzzy = (action_id, alias)

    # 精确匹配优先（最长alias）
    if best_exact:
        return (best_exact[0], best_exact[1], 1.0)

    # 模糊匹配备选
    if best_fuzzy and best_distance < 0.4:
        confidence = 1.0 - best_distance
        return (best_fuzzy[0], best_fuzzy[1], confidence)

    return None


def detect_wake_word(text):
    """
    检测文本中是否包含唤醒词。
    返回: (是否匹配, 匹配到的唤醒词) 或 (False, None)
    """
    text = text.strip().lower()
    for wake in WAKE_WORDS:
        if wake in text:
            return True, wake
    return False, None


def get_random_wake_response():
    """随机返回一句唤醒回应"""
    return random.choice(WAKE_RESPONSES)


# ── 数值型指令正则匹配 ──
import re

NUMERIC_PATTERNS = [
    # (action_id, regex_pattern, feedback_template)
    ("brightness_set", r"(?:亮度|屏幕亮度).*?(\d{1,3})", "亮度已设置为{value}"),
    ("volume_set",     r"(?:音量|声音).*?(\d{1,3})",     "音量已设置为{value}"),
]


def match_numeric_command(text):
    """
    匹配数值型指令（如"亮度调到50"、"音量30"）。
    返回: (action_id, value, feedback_str) 或 None
    """
    text = text.strip().lower()
    for action_id, pattern, feedback_tpl in NUMERIC_PATTERNS:
        m = re.search(pattern, text)
        if m:
            value = int(m.group(1))
            # 限制范围
            if action_id == "brightness_set":
                value = max(0, min(255, value))
            else:
                value = max(0, min(100, value))
            return (action_id, value, feedback_tpl.format(value=value))
    return None


def get_all_aliases():
    """返回所有别名列表（用于数据采集时展示）"""
    return COMMAND_ALIASES
