"""
TTS 语音合成 — CosyVoice（本地模型 + 本地代码）
运行方式: python tts_train.py
"""
import sys
import os
import torch
import hashlib
from collections import OrderedDict
import torchaudio

# CosyVoice 本地代码路径
COSYVOICE_DIR = r"C:\Users\吴哈森\CosyVoice"
MATCHA_DIR = r"C:\Users\吴哈森\CosyVoice\third_party\Matcha-TTS"
sys.path.insert(0, COSYVOICE_DIR)
sys.path.insert(0, MATCHA_DIR)

# 模型路径（已从 ModelScope 下载）
MODEL_DIR = r"E:\pychamprojects\speech_project\pretrained_models\CosyVoice-300M-SFT"
OUTPUT_DIR = "tts_output"

# 反馈短语（与代码中所有返回值精准一致）
PHRASES = OrderedDict([
    # ── 唤醒回复 (command_mapper.py WAKE_RESPONSES) ──
    ("你好，我是优优！", None), ("在！", None), ("你好，有何吩咐？", None), ("干哈！", None),
    ("我的老天奶，请问有什么可以帮到你的？", None), ("你是在叫我吗？", None),
    # ── key_map ──
    ("已返回主页", None), ("已返回", None),
    ("已静音", None), ("声音已恢复", None), ("音量已调高", None), ("音量已调低", None),
    ("亮度已调高", None), ("亮度已调低", None),
    ("已播放", None), ("已暂停", None), ("下一首", None), ("上一首", None),
    ("拍照完成", None), ("控制中心已打开", None),
    ("已上滑", None), ("已下滑", None), ("已左滑", None), ("已右滑", None),
    # ── _smart_toggle ──
    ("蓝牙已打开", None), ("蓝牙已关闭", None), ("蓝牙已切换", None),
    ("蓝牙已经是打开状态", None), ("蓝牙已经是关闭状态", None),
    ("护眼模式已打开", None), ("护眼模式已关闭", None), ("护眼模式已切换", None),
    ("护眼模式已经是打开状态", None), ("护眼模式已经是关闭状态", None),
    ("夜间模式已打开", None), ("夜间模式已关闭", None), ("夜间模式已切换", None),
    ("夜间模式已经是打开状态", None), ("夜间模式已经是关闭状态", None),
    # ── app_map ──
    ("已打开 B站", None), ("已打开 QQ", None), ("已打开 酷狗", None),
    ("已打开 相机", None), ("已打开 设置", None),
    # ── 锁屏亮屏 ──
    ("屏幕已锁定", None), ("屏幕已点亮", None),
    # ── 兜底 ──
    ("指令已执行", None), ("调节失败", None),
    # ── PTT/拒识 ──
    ("嗯？我没听清，能再说一遍吗？", None),
    ("未识别到语音，请大声一点～", None),
    ("请先说「你好优优」唤醒我～", None),
    ("请先说「你好优优」唤醒我，然后再下指令哦～", None),
    # ── NO_CONNECT_REPLIES ──
    ("抱歉，请先连接设备哦～", None),
    ("你不连设备是要我爬网线全互联网找吗！", None),
    ("不连设备不 work～先点连接按钮！", None),
    # ── CHAT_MAP ──
    ("你好呀！", None), ("嗨～有什么可以帮你的？", None), ("嗨嗨！", None),
    ("不客气～", None), ("为我应该做的！", None), ("嘿嘿，客气啦", None),
    ("拜拜！", None), ("再见哦～", None), ("下次见！", None),
    ("我是优优，你的智能语音助手～", None), ("优优！一个爱唠嗑的语音中控～", None),
    ("我叫优优！", None), ("优优～你的专属智能助手", None),
    ("我能帮你控制平板！连上设备后可以开关蓝牙、调亮度、打开App～", None),
    ("嘿嘿，被你发现了！", None), ("谢谢！", None), ("你才笨蛋！", None),
    ("这多不好意思...", None), ("你这么说我会当真的！", None),
    # ── RANDOM_CHAT ──
    ("嗯？我没太明白，你是想控制设备吗？去看看指令说明？", None),
    ("有意思！不过我的主业是控制平板哈哈～", None),
    ("这个不在我的知识库里诶～连上设备我就能帮你啦！", None),
    # ── 截图 ──
    ("已截图", None),
    # ── WiFi（手动切换可能会用到） ──
    ("WiFi已打开", None), ("WiFi已关闭", None),
])
PHRASES = list(PHRASES.keys())


def synthesize():
    """用 CosyVoice 合成所有反馈短语"""
    from cosyvoice.cli.cosyvoice import CosyVoice

    os.makedirs(OUTPUT_DIR, exist_ok=True)

    print("=" * 60)
    print("  CosyVoice TTS — 批量合成反馈语音")
    print(f"  模型: {MODEL_DIR}")
    print("=" * 60)

    print("\n  加载模型...", flush=True)
    cosyvoice = CosyVoice(MODEL_DIR)
    # 列出可用音色，选中文女声
    speakers = cosyvoice.list_available_spks()
    print(f"  [OK] 模型加载成功，可用音色: {speakers}")
    # 优先选 中文女 > 中文男 > 第一个
    spk = "中文女" if "中文女" in speakers else ("中文男" if "中文男" in speakers else speakers[0])
    print(f"  使用音色: {spk}\n")

    sample_rate = cosyvoice.sample_rate
    idx = 0
    for phrase in PHRASES:
        # 文件名：hash 前12位（与 tts_speak.py 缓存规则一致）
        h = hashlib.md5(phrase.encode()).hexdigest()[:12]
        out_path = os.path.join(OUTPUT_DIR, f"{h}.wav")

        if os.path.exists(out_path):
            print(f"  [{idx+1:02d}/{len(PHRASES)}] SKIP 已存在 '{phrase}'")
            idx += 1
            continue

        try:
            # inference_sft 返回生成器
            chunks = list(cosyvoice.inference_sft(phrase, spk, stream=False))
            if chunks:
                audio = torch.cat([c['tts_speech'] for c in chunks], dim=1)
                torchaudio.save(out_path, audio, sample_rate)
                print(f"  [{idx+1:02d}/{len(PHRASES)}] OK '{phrase}'")
            else:
                print(f"  [{idx+1:02d}/{len(PHRASES)}] WARN 空输出 '{phrase}'")
        except Exception as e:
            print(f"  [{idx+1:02d}/{len(PHRASES)}] FAIL '{phrase}': {e}")
        idx += 1

    print(f"\n  完成！{OUTPUT_DIR}/ ({len(os.listdir(OUTPUT_DIR))} 条语音)")


def test():
    """快速测试：合成一句话"""
    from cosyvoice.cli.cosyvoice import CosyVoice
    print("加载模型...")
    cosyvoice = CosyVoice(MODEL_DIR)
    print("合成测试...")
    output = cosyvoice.inference_sft("你好，我是优优！")
    out_path = "test_cosyvoice.wav"
    torchaudio.save(out_path, output["tts_speech"], 22050)
    print(f"✅ 保存到 {out_path}")


if __name__ == "__main__":
    import sys
    if len(sys.argv) > 1 and sys.argv[1] == "test":
        test()
    else:
        synthesize()
