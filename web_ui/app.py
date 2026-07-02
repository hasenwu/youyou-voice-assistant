"""
Flask 后端 — 智能语音中控「优优」
API: /api/connect  /api/execute  /api/voice_start  /api/voice_stop  /api/voice_result  /api/chat
"""
import sys
import os
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, PROJECT_ROOT)
os.chdir(PROJECT_ROOT)

import time
import re
import random
import json
import uuid
import threading
import subprocess
import pyaudio
import wave
from flask import Flask, render_template, request, jsonify
from flask_cors import CORS

from command_mapper import (
    COMMAND_ALIASES, WAKE_WORDS, WAKE_RESPONSES, TRAINING_LABELS,
    detect_wake_word, get_random_wake_response, match_command, match_numeric_command
)
from tts_speak import speak, preload_common, preload_all_feedback
from adb_executor import get_executor, get_config

app = Flask(__name__)
CORS(app)

# ════════════════════════════════════════
#  全局状态
# ════════════════════════════════════════
STATE = {
    "connected": False,
    "listening": False,
    "voice_results": [],       # 语音识别结果队列
    "last_wake_time": 0,
}

SKIP_WAKE = True  # ⚠️ 唤醒词未训练前跳过校验，说话直接执行指令

_listener = None
_asr_model = None
_lock = threading.Lock()

# ════════════════════════════════════════
#  人格回复
# ════════════════════════════════════════
NO_CONNECT_REPLIES = [
    "抱歉，请先连接设备哦～",
    "你不连设备是要我爬网线全互联网找吗！",
    "不连设备不 work～先点连接按钮！",
]

CHAT_MAP = {
    "你好": ["你好呀！", "嗨～有什么可以帮你的？", "嗨嗨！"],
    "谢谢": ["不客气～", "为我应该做的！", "嘿嘿，客气啦"],
    "再见": ["拜拜！", "再见哦～", "下次见！"],
    "你是谁": ["我是优优，你的智能语音助手～", "优优！一个爱唠嗑的语音中控～"],
    "你叫": ["我叫优优！", "优优～你的专属智能助手"],
    "干什么": ["我能帮你控制平板！连上设备后可以开关蓝牙、调亮度、打开App～"],
    "可爱": ["嘿嘿，被你发现了！", "谢谢！"], "笨蛋": ["你才笨蛋！"],
    "爱你": ["😳 这多不好意思...", "你这么说我会当真的！"],
}

RANDOM_CHAT = [
    "嗯？我没太明白，你是想控制设备吗？去看看指令说明？",
    "有意思！不过我的主业是控制平板哈哈～",
    "这个不在我的知识库里诶～连上设备我就能帮你啦！",
]


# ── 统一执行器 ──
_executor = get_executor()


def _adb(cmd):
    """兼容层：web_ui 内部直接调用 ADB 的地方"""
    return _executor._adb(cmd)


# ── 状态检测（委托给统一执行层） ──
def _get_bluetooth_state():
    return _executor.get_bluetooth_state()

def _get_night_mode_state():
    return _executor.get_night_mode_state()

def _get_eye_care_state():
    return _executor.get_eye_care_state()

def _get_screen_state():
    return _executor.get_screen_state()


# ── 方向性开关逻辑（委托给统一执行层） ──
def _parse_toggle_intent(alias):
    return _executor._parse_toggle_intent(alias)


def _smart_toggle(action_id, alias, coords=None, toggle_map=None):
    """兼容层：委托给统一执行器的智能开关"""
    return _executor._smart_toggle(action_id, alias)


def _exec(action_id, value=None, alias=""):
    """指令执行：委托给统一执行层"""
    return _executor.execute(action_id, value=value, alias=alias)


def _chat_reply(text):
    t = text.strip().lower()
    for key, replies in CHAT_MAP.items():
        if key in t:
            return random.choice(replies)
    return random.choice(RANDOM_CHAT)


# ════════════════════════════════════════
#  API 路由
# ════════════════════════════════════════
@app.route("/")
def index():
    return render_template("index.html")

@app.route("/api/connect", methods=["POST"])
def api_connect():
    data = request.get_json()
    ip = data.get("ip", "").strip()
    if not ip:
        return jsonify({"ok": False, "msg": "请输入 IP"})
    ok, msg = _executor.connect(ip)
    STATE["connected"] = ok
    if ok:
        _executor.start_auto_reconnect()
    return jsonify({"ok": ok, "msg": msg})

@app.route("/api/execute", methods=["POST"])
def api_execute():
    text = request.get_json().get("text", "").strip()
    if not text:
        return jsonify({"ok": False, "msg": "输入为空"})

    # 1. 尝试匹配指令
    cmd = match_command(text)
    num = match_numeric_command(text)

    if cmd or num:
        if not STATE["connected"]:
            return jsonify({"ok": False, "msg": random.choice(NO_CONNECT_REPLIES), "type": "no_connect"})
        if cmd:
            result = _exec(cmd[0], None, alias=cmd[1])
        else:
            result = _exec(num[0], num[1])
        _mirror_trigger()  # 命令执行后立即截图
        return jsonify({"ok": True, "msg": result, "type": "command"})

    # 2. 普通聊天
    return jsonify({"ok": True, "msg": _chat_reply(text), "type": "chat"})

@app.route("/api/voice_start", methods=["POST"])
def api_voice_start():
    if STATE["listening"]:
        return jsonify({"ok": True, "msg": "已在监听中"})
    if STATE.get("loading"):
        return jsonify({"ok": False, "msg": "模型加载中，请稍候..."})
    if not STATE["connected"]:
        return jsonify({"ok": False, "msg": "请先连接设备"})

    STATE["loading"] = True
    try:
        # 预加载 ASR 模型
        asr = _get_asr()
        if not asr:
            return jsonify({"ok": False, "msg": "ASR 模型未加载，请检查 whisper_finetuned/"})

        # 停止旧监听器
        global _listener
        if _listener:
            try:
                _listener.stop()
            except Exception:
                pass
            _listener = None

        from voice_listener import VoiceListener
        vl_cfg = get_config().get("voice_listener", {})
        fname = f"temp_{uuid.uuid4().hex[:8]}.wav"
        _listener = VoiceListener(
            threshold=vl_cfg.get("threshold_rms", 600),
            rate=vl_cfg.get("sample_rate", 16000),
            record_seconds=2, output_path=fname,
            vad_threshold=vl_cfg.get("vad_prob_threshold", 0.5),
            silence_timeout_ms=vl_cfg.get("silence_timeout_ms", 800),
            max_record_seconds=vl_cfg.get("max_record_seconds", 6),
        )
        _listener.start()
        STATE["listening"] = True
        threading.Thread(target=_poll_voice, daemon=True).start()
        return jsonify({"ok": True, "msg": "语音监听已开启"})
    finally:
        STATE["loading"] = False

@app.route("/api/voice_stop", methods=["POST"])
def api_voice_stop():
    global _listener
    if _listener:
        _listener.stop()
        _listener = None
    STATE["listening"] = False
    return jsonify({"ok": True, "msg": "语音监听已关闭"})

# ════════════════════════════════════════
#  PTT 按键说话（零VAD延迟）
# ════════════════════════════════════════

_ptt_state = {
    "recording": False,
    "stream": None,
    "audio": None,       # 持久 PyAudio 实例，整个服务生命周期不 terminate
    "frames": [],
    "init": False,
}

def _ptt_init():
    """一次性：初始化 PyAudio + 打开持久流 + 启动常驻读线程"""
    if _ptt_state["init"] and _ptt_state["audio"] is not None:
        return
    audio = pyaudio.PyAudio()
    stream = audio.open(
        format=pyaudio.paInt16, channels=1, rate=16000,
        input=True, frames_per_buffer=1024,
    )
    _ptt_state["audio"] = audio
    _ptt_state["stream"] = stream
    _ptt_state["init"] = True
    threading.Thread(target=_ptt_persist_loop, daemon=True).start()
    print("[PTT] 持久流已启动 (按V瞬间开始采集)", flush=True)

def _ptt_persist_loop():
    """常驻线程：持续读麦克风，只在 recording=True 时存帧"""
    stream = _ptt_state["stream"]
    while _ptt_state["audio"] is not None:
        try:
            data = stream.read(1024, exception_on_overflow=False)
        except OSError:
            break
        except Exception:
            break
        if _ptt_state["recording"]:
            _ptt_state["frames"].append(data)

def _speech_duration(raw_bytes):
    """估算实际说话时长（剔除首尾静音），返回秒"""
    import numpy as np
    samples = np.frombuffer(raw_bytes, dtype=np.int16).astype(np.float32)
    if len(samples) == 0:
        return 0.0
    energy = np.abs(samples)
    threshold = max(np.mean(energy) * 0.25, 200.0)  # 自适应阈值，最低200
    active = energy > threshold
    idx = np.where(active)[0]
    if len(idx) < 160:  # < 10ms 视为无效
        return 0.0
    return (idx[-1] - idx[0] + 1) / 16000.0

@app.route("/api/ptt_start", methods=["POST"])
def api_ptt_start():
    """按下按钮 → 开始采集（持久流已运行，瞬间响应）"""
    global _ptt_state
    if _ptt_state["recording"]:
        return jsonify({"ok": False, "msg": "已在录音中"})

    t0 = time.time()
    _ptt_init()
    _ptt_state["frames"] = []
    _ptt_state["recording"] = True
    print(f"[PTT] 开始采集 ({time.time()-t0:.2f}s)", flush=True)
    return jsonify({"ok": True, "msg": "录音中…"})

@app.route("/api/ptt_stop", methods=["POST"])
def api_ptt_stop():
    """松开按钮 → 停止录音 → ASR → 执行 → 返回"""
    global _ptt_state
    if not _ptt_state["recording"]:
        # 可能 ptt_start 还在开流，等一会儿
        for _ in range(20):
            time.sleep(0.1)
            if _ptt_state["recording"]:
                break
        if not _ptt_state["recording"]:
            return jsonify({"ok": False, "msg": "未在录音"})

    _ptt_state["recording"] = False
    time.sleep(0.2)  # 等持久线程写完最后一帧

    if not _ptt_state["frames"]:
        return jsonify({"ok": False, "msg": "没有录到声音"})

    import os
    os.makedirs("ptt_recordings", exist_ok=True)
    ts = int(time.time() * 1000)
    fname = f"ptt_recordings/ptt_{ts}.wav"
    wf = wave.open(fname, 'wb')
    wf.setnchannels(1)
    wf.setsampwidth(2)
    wf.setframerate(16000)
    wf.writeframes(b''.join(_ptt_state["frames"]))
    wf.close()

    raw_bytes = b''.join(_ptt_state["frames"])
    frame_count = len(_ptt_state["frames"])
    duration = len(raw_bytes) / 32000
    speech_dur = _speech_duration(raw_bytes)  # 实际说话时长（剔除首尾静音）
    print(f"[PTT] 停止录音 → {frame_count} 帧 (总{duration:.2f}s, 语音{speech_dur:.2f}s) → {fname}", flush=True)

    # ASR
    asr = _get_asr()
    text, confidence = asr.recognize(fname)
    print(f"[PTT] ASR: '{text}' (conf={confidence:.3f})", flush=True)

    # ── 修正1：ASR常把"返回主页"误识为"返回"，用实际语音时长区分 ──
    # "返回"语音约0.25~0.45s，"返回主页"语音约0.7~1.2s
    if text == "返回" and speech_dur > 0.6:
        print(f"[PTT] 语音时长 {speech_dur:.2f}s → 修正为「返回主页」", flush=True)
        text = "返回主页"

    # ── 低置信度拒识：模型很犹豫时不如让用户再说一次 ──
    # cf. "返回主页"→"打开XX"时 conf 常 <0.4，真"打开XX"时 conf 常 >0.5
    if confidence < 0.4 and text:
        print(f"[PTT] 置信度过低 conf={confidence:.3f}，拒绝执行 '{text}'", flush=True)
        threading.Thread(target=speak, args=("嗯？我没听清，能再说一遍吗？",), daemon=True).start()
        return jsonify({"ok": True, "user": "(低置信度)", "bot": "嗯？我没听清，能再说一遍吗？"})

    if not text:
        return jsonify({"ok": True, "user": "(无声音)", "bot": "未识别到语音，请大声一点～"})

    # 唤醒 + 指令匹配
    is_wake, wake_word = detect_wake_word(text)
    now = time.time()
    in_window = (now - STATE["last_wake_time"]) < 8
    cmd = match_command(text)
    num = match_numeric_command(text)

    if is_wake and cmd and cmd[0] in ("wake_youyou", "wake_heyyou"):
        STATE["last_wake_time"] = now
        resp = get_random_wake_response()
        threading.Thread(target=speak, args=(resp,), daemon=True).start()
        return jsonify({"ok": True, "user": text, "bot": resp})

    if is_wake:
        STATE["last_wake_time"] = now
        resp = get_random_wake_response()
        threading.Thread(target=speak, args=(resp,), daemon=True).start()
        if cmd and cmd[0] not in ("wake_youyou", "wake_heyyou"):
            exec_res = _exec(cmd[0], None, alias=cmd[1])
            _mirror_trigger()
            threading.Thread(target=speak, args=(exec_res,), daemon=True).start()
            return jsonify({"ok": True, "user": text, "bot": resp + " " + exec_res})
        if num:
            exec_res = _exec(num[0], num[1])
            _mirror_trigger()
            threading.Thread(target=speak, args=(exec_res,), daemon=True).start()
            return jsonify({"ok": True, "user": text, "bot": resp + " " + exec_res})
        return jsonify({"ok": True, "user": text, "bot": resp})

    if cmd or num:
        if not in_window and not SKIP_WAKE:
            return jsonify({"ok": True, "user": text, "bot": "请先说「你好优优」唤醒我～"})
        try:
            exec_res = _exec(cmd[0], None, alias=cmd[1]) if cmd else _exec(num[0], num[1])
            _mirror_trigger()
        except Exception as e:
            exec_res = f"执行失败: {e}"
        threading.Thread(target=speak, args=(exec_res,), daemon=True).start()
        return jsonify({"ok": True, "user": text, "bot": exec_res})

    return jsonify({"ok": True, "user": text, "bot": _chat_reply(text)})

@app.route("/api/ptt_abort", methods=["POST"])
def api_ptt_abort():
    """强制停止录音（不管卡在哪个状态）"""
    global _ptt_state
    _ptt_state["recording"] = False
    _ptt_state["frames"] = []
    print("[PTT] 强制停止", flush=True)
    return jsonify({"ok": True, "msg": "已强制停止"})

@app.route("/api/voice_result", methods=["GET"])
def api_voice_result():
    with _lock:
        if STATE["voice_results"]:
            return jsonify(STATE["voice_results"].pop(0))
    return jsonify({})

@app.route("/api/status", methods=["GET"])
def api_status():
    return jsonify({
        "connected": STATE["connected"],
        "listening": STATE["listening"],
    })

@app.route("/api/commands", methods=["GET"])
def api_commands():
    return jsonify({
        "labels": TRAINING_LABELS,
        "aliases": COMMAND_ALIASES
    })


@app.route("/api/debug_state", methods=["GET"])
def api_debug_state():
    """查看设备三种开关的原始状态（调试用）"""
    bt_raw = _adb("settings get global bluetooth_on")
    nm_raw = _adb("settings get secure ui_night_mode")
    ec_raw = _adb("settings get system blue_light_filter")
    return jsonify({
        "bluetooth": {"raw": bt_raw, "parsed": _get_bluetooth_state()},
        "night_mode": {"raw": nm_raw, "parsed": _get_night_mode_state()},
        "eye_care": {"raw": ec_raw, "parsed": _get_eye_care_state()},
        "screen": {"parsed": _get_screen_state()},
    })


@app.route("/api/disconnect", methods=["POST"])
def api_disconnect():
    msg = _executor.disconnect()
    STATE["connected"] = False
    global _mirror_running
    _mirror_running = False
    return jsonify({"ok": True, "msg": msg})


@app.route("/api/recordings", methods=["GET"])
def api_recordings():
    """列出 ptt_recordings/ 下最近 50 条录音"""
    import glob as _glob
    rec_dir = os.path.join(PROJECT_ROOT, "ptt_recordings")
    files = []
    try:
        for f in sorted(_glob.glob(os.path.join(rec_dir, "ptt_*.wav")), reverse=True)[:50]:
            fname = os.path.basename(f)
            try:
                ts_ms = int(fname.replace("ptt_", "").replace(".wav", ""))
                ts_str = time.strftime("%m-%d %H:%M:%S", time.localtime(ts_ms / 1000))
            except Exception:
                ts_str = "unknown"
            size = os.path.getsize(f)
            files.append({"name": fname, "time": ts_str, "size": size})
    except Exception:
        pass
    return jsonify({"files": files})


@app.route("/api/recording/<filename>")
def api_recording_file(filename):
    from flask import send_from_directory
    rec_dir = os.path.join(PROJECT_ROOT, "ptt_recordings")
    return send_from_directory(rec_dir, filename)


# ════════════════════════════════════════
#  ASR 测试 + 批量测试日志
# ════════════════════════════════════════
import datetime as _dt

_ASR_REC_DIR = os.path.join(PROJECT_ROOT, "asr_test_recordings")
_ASR_LOG_PATH = os.path.join(PROJECT_ROOT, "asr_test_log.jsonl")
os.makedirs(_ASR_REC_DIR, exist_ok=True)


def _asr_log_write(entry: dict):
    """追加一条 ASR 测试日志到 asr_test_log.jsonl"""
    entry["ts"] = _dt.datetime.now().isoformat(timespec="seconds")
    with open(_ASR_LOG_PATH, "a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")
    print(f"[ASR日志] {'✅' if entry.get('pass') else '❌'} 期望={entry.get('expected','?')} 预测={entry.get('text','?')} 原始={entry.get('raw_text','?')}", flush=True)


@app.route("/api/asr_test", methods=["POST"])
def api_asr_test():
    """接收前端录音 wav + 可选 expected 标签，返回 ASR 结果 + debug 信息"""
    if 'audio' not in request.files:
        return jsonify({"ok": False, "msg": "无音频数据"})
    import tempfile as _tmp
    expected = request.form.get("expected", "").strip()
    f = request.files['audio']
    tmp = _tmp.NamedTemporaryFile(suffix='.wav', delete=False)
    tmp_path = tmp.name
    f.save(tmp_path)
    tmp.close()
    try:
        asr = _get_asr()
        if not asr:
            return jsonify({"ok": False, "msg": "ASR 模型未加载"})
        text, conf, debug = asr.recognize_with_debug(tmp_path)

        # 保存录音文件（以期望标签+时间戳命名）
        tag = expected if expected else text
        safe_tag = re.sub(r'[\\/:*?"<>|]', '_', tag)
        ts_str = _dt.datetime.now().strftime("%H%M%S")
        rec_filename = f"{safe_tag}_{ts_str}.wav"
        rec_path = os.path.join(_ASR_REC_DIR, rec_filename)
        try:
            import shutil
            shutil.copy2(tmp_path, rec_path)
        except Exception:
            rec_filename = ""

        # 判断是否通过
        passed = (text == expected) if expected else None

        # 写入日志文件
        log_entry = {
            "expected": expected,
            "text": text,
            "raw_text": debug["raw_text"],
            "raw_conf": debug["raw_conf"],
            "confidence": round(conf, 4),
            "corrected": debug["corrected"],
            "edit_dist": debug["edit_dist"],
            "duration_sec": debug["duration_sec"],
            "sample_rate": debug["sample_rate"],
            "num_frames": debug["num_frames"],
            "pass": passed,
            "rec_file": rec_filename,
        }
        _asr_log_write(log_entry)

        return jsonify({
            "ok": True,
            "text": text,
            "confidence": round(conf, 4),
            "raw_text": debug["raw_text"],
            "raw_conf": debug["raw_conf"],
            "corrected": debug["corrected"],
            "edit_dist": debug["edit_dist"],
            "duration_sec": debug["duration_sec"],
            "pass": passed,
            "rec_file": rec_filename,
        })
    except Exception as e:
        return jsonify({"ok": False, "msg": str(e)})
    finally:
        try:
            os.unlink(tmp_path)
        except Exception:
            pass


@app.route("/api/asr_test_clear_log", methods=["POST"])
def api_asr_test_clear_log():
    """清空当前 asr_test_log.jsonl（开始新一轮批量测试前调用）"""
    try:
        if os.path.exists(_ASR_LOG_PATH):
            os.remove(_ASR_LOG_PATH)
    except Exception:
        pass
    # 清空录音目录
    try:
        import shutil
        if os.path.exists(_ASR_REC_DIR):
            shutil.rmtree(_ASR_REC_DIR)
        os.makedirs(_ASR_REC_DIR, exist_ok=True)
    except Exception:
        pass
    return jsonify({"ok": True})


@app.route("/api/asr_test_summary", methods=["GET"])
def api_asr_test_summary():
    """读取 asr_test_log.jsonl 并返回汇总统计"""
    if not os.path.exists(_ASR_LOG_PATH):
        return jsonify({"ok": False, "msg": "无日志文件"})
    entries = []
    with open(_ASR_LOG_PATH, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                try:
                    entries.append(json.loads(line))
                except Exception:
                    pass
    total = len(entries)
    passed = sum(1 for e in entries if e.get("pass") is True)
    failed = sum(1 for e in entries if e.get("pass") is False)
    no_expected = sum(1 for e in entries if e.get("pass") is None)
    failed_list = [e for e in entries if e.get("pass") is False]
    return jsonify({
        "ok": True,
        "total": total,
        "passed": passed,
        "failed": failed,
        "no_expected": no_expected,
        "accuracy": round(passed / (passed + failed) * 100, 2) if (passed + failed) > 0 else 0,
        "failed_list": [{
            "expected": e.get("expected"),
            "text": e.get("text"),
            "raw_text": e.get("raw_text"),
            "raw_conf": e.get("raw_conf"),
            "confidence": e.get("confidence"),
        } for e in failed_list],
    })


# ════════════════════════════════════════
#  屏幕镜像（ADB 截图轮询）
# ════════════════════════════════════════
_mirror_running = False
_mirror_capture_event = threading.Event()
MIRROR_PNG = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static", "mirror.png")


def _mirror_screencap():
    """单次截图：优先 PNG（WiFi ADB 传输 ~200KB 快），失败回退 raw→JPEG"""
    # 路径1：adb screencap -p → PNG，WiFi 传输仅 200-500KB，比 raw 8MB 快得多
    try:
        r = subprocess.run(
            "adb exec-out screencap -p",
            shell=True, capture_output=True, timeout=3,
        )
        if r.returncode == 0 and r.stdout:
            with open(MIRROR_PNG, "wb") as f:
                f.write(r.stdout)
            return True
    except Exception:
        pass

    # 路径2：回退 raw screencap → PIL JPEG（设备端零编码，但 raw 传输量大）
    try:
        r2 = subprocess.run(
            "adb exec-out screencap",
            shell=True, capture_output=True, timeout=2,
        )
        if r2.returncode == 0 and len(r2.stdout) >= 12:
            import struct
            w = struct.unpack_from('<I', r2.stdout, 0)[0]
            h = struct.unpack_from('<I', r2.stdout, 4)[0]
            fmt = struct.unpack_from('<I', r2.stdout, 8)[0]
            pixels = r2.stdout[12:]
            bpp = 4 if fmt in (1, 2) else (3 if fmt == 3 else 0)
            if bpp and len(pixels) >= w * h * bpp:
                from PIL import Image
                mode = 'RGBA' if fmt == 1 else ('RGBX' if fmt == 2 else 'RGB')
                img = Image.frombytes(mode, (w, h), pixels[:w * h * bpp])
                if mode in ('RGBA', 'RGBX'):
                    img = img.convert('RGB')
                img.save(MIRROR_PNG, 'JPEG', quality=75)
                return True
    except Exception:
        pass
    return False


def _mirror_loop():
    """后台 daemon 线程：循环截图 → 写入 mirror.png"""
    global _mirror_running
    while _mirror_running:
        _mirror_screencap()
        _mirror_capture_event.wait(timeout=0.3)
        _mirror_capture_event.clear()


def _mirror_trigger():
    """命令执行后立即异步截图：启动后台线程直接截 + 唤醒循环 + 延迟追截"""
    if _mirror_running:
        threading.Thread(target=_mirror_screencap, daemon=True).start()  # 立刻截
        _mirror_capture_event.set()   # 唤醒循环
        threading.Thread(target=_mirror_delayed_cap, daemon=True).start()  # 追截


def _mirror_delayed_cap():
    """延迟 0.1s 追截，确保设备 UI 已刷新"""
    time.sleep(0.1)
    _mirror_screencap()


@app.route("/api/mirror_start", methods=["POST"])
def api_mirror_start():
    global _mirror_running
    if not _mirror_running:
        _mirror_running = True
        threading.Thread(target=_mirror_loop, daemon=True).start()
    return jsonify({"ok": True, "ts": time.time()})


@app.route("/api/mirror_stop", methods=["POST"])
def api_mirror_stop():
    global _mirror_running
    _mirror_running = False
    return jsonify({"ok": True})


@app.route("/api/mirror_status", methods=["GET"])
def api_mirror_status():
    return jsonify({"running": _mirror_running})


# ════════════════════════════════════════
#  语音后台 + ASR
# ════════════════════════════════════════
def _poll_voice():
    print("[Voice] 后台轮询启动", flush=True)
    while STATE["listening"] and _listener:
        try:
            path = _listener.get_next()
            if path:
                print(f"[Voice] 检测到录音: {path}", flush=True)
                _process_audio(path)
        except Exception as e:
            print(f"[Voice] 处理异常: {e}", flush=True)
        time.sleep(0.2)
    print("[Voice] 后台轮询结束", flush=True)

def _process_audio(filepath):
    print(f"[Voice] 开始处理: {filepath}", flush=True)
    asr = _get_asr()
    if not asr:
        print("[Voice] ASR 未加载", flush=True)
        _push_voice(None, "ASR 模型未加载")
        return

    text, confidence = asr.recognize(filepath)
    print(f"[Voice] ASR 结果: '{text}' (置信度: {confidence:.3f})", flush=True)

    if not text:
        _push_voice(None, "未识别到语音，请大声一点或靠近麦克风")
        return

    # 低置信度拒识：不确定时宁愿不执行，避免瞎猜指令
    if confidence < 0.0:  # 关闭阈值：相近指令（高/低、开/关）模型会自信地错，拦不住
        print(f"[Voice] 置信度过低 ({confidence:.3f})，拒绝执行", flush=True)
        threading.Thread(target=speak, args=("嗯？我没听清，能再说一遍吗？",), daemon=True).start()
        _push_voice(text, "嗯？我没听清，能再说一遍吗？")
        return

    print(f"[Voice] 唤醒检测...", flush=True)
    is_wake, wake_word = detect_wake_word(text)
    now = time.time()
    in_window = (now - STATE["last_wake_time"]) < 8
    cmd = match_command(text)
    num = match_numeric_command(text)
    print(f"[Voice] 唤醒={is_wake} 指令={cmd is not None} 数值={num is not None}", flush=True)

    if is_wake:
        STATE["last_wake_time"] = now
        resp = get_random_wake_response()
        _push_voice(text, resp)
        threading.Thread(target=speak, args=(resp,), daemon=True).start()
        # 如果同时匹配了指令（如"你好优优"本身），跳过执行
        if cmd and cmd[0] not in ("wake_youyou", "wake_heyyou"):
            exec_res = _exec(cmd[0], None, alias=cmd[1])
            _push_voice(None, exec_res)
            threading.Thread(target=speak, args=(exec_res,), daemon=True).start()
        return

    if cmd or num:
        if not in_window and not SKIP_WAKE:
            _push_voice(text, "请先说「你好优优」唤醒我，然后再下指令哦～")
            return
        if cmd:
            exec_res = _exec(cmd[0], None, alias=cmd[1])
        else:
            exec_res = _exec(num[0], num[1])
        _push_voice(text, exec_res)
        threading.Thread(target=speak, args=(exec_res,), daemon=True).start()
        return

    _push_voice(text, _chat_reply(text))

def _push_voice(user_text, bot_text):
    print(f"[Voice] push: user={user_text} bot={bot_text}", flush=True)
    with _lock:
        STATE["voice_results"].append({
            "user": user_text,
            "bot": bot_text,
            "timestamp": time.time()
        })

def _get_asr():
    global _asr_model
    if _asr_model is None:
        try:
            from asr_inference_onnx import AsrInferenceONNX
            print("[ASR] 正在加载 ONNX 模型...", flush=True)
            _asr_model = AsrInferenceONNX()
            print("[ASR] ONNX 模型加载成功", flush=True)
        except Exception as e:
            print(f"[ASR] ONNX 加载失败: {e}，回退 PyTorch...", flush=True)
            try:
                from asr_inference import AsrInference
                print("[ASR] 正在加载 PyTorch 模型...", flush=True)
                _asr_model = AsrInference()
                print("[ASR] PyTorch 模型加载成功", flush=True)
            except Exception as e2:
                print(f"[ASR] PyTorch 也加载失败: {e2}", flush=True)
                _asr_model = False
    return _asr_model if _asr_model is not False else None


if __name__ == "__main__":
    print("[优优] 智能语音中控已启动")
    print("   正在预加载 ASR 模型（ONNX）...", flush=True)
    _get_asr()  # 启动时加载，避免首次按 V 等 10 秒
    print("   正在预热麦克风硬件...", flush=True)
    _ptt_init()  # 启动时打开持久流，让麦克风硬件预热稳定
    time.sleep(1.5)  # 等硬件 AGC 稳定
    print("   正在后台预缓存 TTS 短语...", flush=True)
    preload_common()  # 加载 CosyVoice 模型
    preload_all_feedback()  # 后台生成所有高频反馈 WAV
    print("   打开浏览器访问: http://127.0.0.1:5000")
    app.run(host="0.0.0.0", port=5000, debug=False, threaded=True)
