# -*- coding: utf-8 -*-
"""本地交互平台（零第三方依赖：http.server + ThreadingHTTPServer）。

  python src/server.py            # 默认 http://127.0.0.1:8765
  python src/server.py --port 9000
  python src/server.py --mock     # 强制离线模拟（断网兜底）

接口：
  GET  /                      网页
  GET  /static/*              前端资源
  GET  /audio/<文件名>         合成出来的音频
  GET  /api/status            当前配置、真实/模拟状态
  POST /api/turn              跑一轮（text 或 audio_path，mode 可为 both）
  POST /api/record/start      开始录音
  POST /api/record/stop       停止录音
  POST /api/reset             清空当前会话历史
  POST /api/mock              切换 模拟/真实
"""
import argparse
import json
import socket
import sys
import threading
import webbrowser
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlparse

sys.path.insert(0, str(Path(__file__).resolve().parent))

import config as appconfig  # noqa: E402

ROOT = appconfig.ROOT
import record as recorder  # noqa: E402
from pipeline import EMOTION_ZH, Pipeline  # noqa: E402

WEB_DIR = ROOT / "web"
AUDIO_OUT = ROOT / "audio" / "output"
AUDIO_IN = ROOT / "audio" / "input"

CFG = appconfig.load_config()
KEY = appconfig.api_key()  # .env 里现在是空的，Key 由网页端填写
PIPE = Pipeline(CFG, mock=not bool(KEY), run_tag="web")


def mask_key(k):
    if not k:
        return ""
    if len(k) <= 10:
        return "*" * len(k)
    return k[:3] + "…" + k[-4:]


def write_env(key, remember):
    """只有用户勾了"记住"才把 Key 写回本机 .env（.env 不进版本库）。"""
    path = appconfig.ROOT / ".env"
    if remember and key:
        path.write_text(
            "# 百炼 API Key（网页端勾选\"记住\"后保存在本机，不提交、不外传）\n"
            "DASHSCOPE_API_KEY=%s\n" % key,
            encoding="utf-8",
        )
    elif not key:
        path.write_text(
            "# 百炼 API Key：由网页端填写，这里保持为空\nDASHSCOPE_API_KEY=\n",
            encoding="utf-8",
        )


def set_key(new_key, remember=False):
    global KEY
    KEY = (new_key or "").strip()
    PIPE.key = KEY
    PIPE.mock = not bool(KEY)
    write_env(KEY, remember)

HISTORY = {"sessions": {}, "lock": threading.Lock()}
MIME = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "application/javascript; charset=utf-8",
    ".wav": "audio/wav",
    ".mp3": "audio/mpeg",
    ".svg": "image/svg+xml",
    ".ico": "image/x-icon",
}


class Recorder:
    """MCI 命令有线程亲和性，所以 start/stop 都交给同一个工作线程执行。"""

    def __init__(self, max_seconds=30):
        self.thread = None
        self.stop_event = threading.Event()
        self.started = threading.Event()
        self.error = None
        self.path = None
        self.max_seconds = max_seconds

    def start(self, path):
        if self.thread and self.thread.is_alive():
            raise RuntimeError("正在录音中，先结束当前这段")
        self.path = Path(path)
        self.error = None
        self.stop_event.clear()
        self.started.clear()
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()
        if not self.started.wait(timeout=6):
            raise RuntimeError("录音启动超时")
        if self.error:
            raise RuntimeError(self.error)

    def _run(self):
        try:
            rec = recorder.MciRecorder(self.path)
            rec.start()
            self.started.set()
            self.stop_event.wait(timeout=self.max_seconds)
            self.path = rec.stop()
        except Exception as e:  # 设备被占用、没有麦克风等
            self.error = str(e)
            self.started.set()

    def stop(self):
        if not (self.thread and self.thread.is_alive()):
            raise RuntimeError("当前没有在录音")
        self.stop_event.set()
        self.thread.join(timeout=15)
        if self.error:
            raise RuntimeError(self.error)
        return self.path

    @property
    def active(self):
        return bool(self.thread and self.thread.is_alive())


REC = Recorder()


# ------------------------------------------------------------------ 业务
def history_for(session, mode):
    with HISTORY["lock"]:
        sess = HISTORY["sessions"].setdefault(session, {})
        return sess.setdefault(mode, [])


def trim(hist, keep_turns):
    keep = keep_turns * 2
    if len(hist) > keep:
        del hist[: len(hist) - keep]


def shape(rec):
    """把内部记录压成前端要的字段。"""
    if rec.get("error"):
        return {"mode": rec.get("mode"), "error": rec["error"]}
    llm = rec["llm"]
    inp = rec["input"]
    audio_url = None
    if rec.get("tts"):
        audio_url = "/audio/" + Path(rec["tts"]["audio_path"]).name
    return {
        "mode": rec["mode"],
        "reply": llm["reply_text"],
        "chars": llm["reply_chars"],
        "asr_text": inp.get("asr_text"),
        "emotion": inp.get("audio_emotion") or inp.get("asr_emotion"),
        "emotion_zh": inp.get("audio_emotion_zh")
        or EMOTION_ZH.get(inp.get("audio_emotion") or inp.get("asr_emotion") or "", ""),
        "asr_emotion": inp.get("asr_emotion"),
        "emotion_source": inp.get("emotion_source"),
        "tts_text": (rec.get("tts") or {}).get("tts_text"),
        # 展示用清洗后的文本：所见即所听，避免屏幕上"一句一断"
        "display_text": (rec.get("tts") or {}).get("tts_text") or llm["reply_text"],
        "latency": rec["latency_ms"],
        "audio_url": audio_url,
        "prompt_sha1": rec["prompt"].get("sha1"),
        "voice": rec["prompt"].get("voice"),
        "desc": CFG["profiles"].get(rec["mode"], {}).get("desc", ""),
        "error": None,
    }


def do_turn(data):
    mode = data.get("mode") or "optimized"
    text = (data.get("text") or "").strip()
    audio_path = data.get("audio_path")
    session = data.get("session") or "default"

    if mode == "both":
        modes = ["baseline", "optimized"]
    elif mode in CFG["profiles"]:
        modes = [mode]
    else:
        return {"error": "未知版本：%s" % mode}

    if not text and not audio_path:
        return {"error": "没有输入内容"}

    override = None
    if audio_path:
        if not Path(audio_path).exists():
            return {"error": "音频文件不存在"}
        try:
            override = PIPE.listen(audio_path)
        except Exception as e:
            return {"error": "识别失败：%s" % e}
        if not (override.get("text") or "").strip():
            return {"error": "没识别到内容，可能没有录到声音"}

    results = []
    for m in modes:
        hist = history_for(session, m)
        turn_no = len(hist) // 2 + 1
        rec = PIPE.run_turn(
            m,
            text=text if not audio_path else None,
            audio_path=audio_path,
            input_override=override,
            history=hist,
            do_tts=True,
            session_id=session,
            turn_id=turn_no,
        )
        if not rec.get("error"):
            hist.append({"role": "user", "content": rec["input"]["asr_text"]})
            hist.append({"role": "assistant", "content": rec["llm"]["reply_text"]})
            trim(hist, int(CFG["llm"].get("history_turns", 6)))
        results.append(shape(rec))

    return {"results": results, "mock": PIPE.mock, "run_file": str(PIPE.jsonl_path)}


def status():
    return {
        "mock": PIPE.mock,
        "has_key": bool(KEY),
        "key_hint": mask_key(KEY),
        "scenario": CFG.get("scenario"),
        "models": CFG["models"],
        "profiles": {
            k: {"desc": v.get("desc", ""), "voice": v.get("voice", "")}
            for k, v in CFG["profiles"].items()
        },
        # 界面上展示哪几个版本（config.ui.profiles）；批量评测仍可用全部 profile
        "ui_profiles": CFG.get("ui", {}).get("profiles")
        or list(CFG["profiles"].keys()),
        "temperature": CFG["llm"]["temperature"],
        "max_tokens": CFG["llm"]["max_tokens"],
        "dimensions": CFG.get("eval", {}).get("dimensions", []),
        "run_file": str(PIPE.jsonl_path),
    }


# ------------------------------------------------------------------ HTTP
def safe_join(base, name):
    target = (base / name).resolve()
    try:
        target.relative_to(base.resolve())
    except ValueError:
        return None
    return target


class Handler(BaseHTTPRequestHandler):
    server_version = "EQDemo/1.0"

    def log_message(self, fmt, *args):  # 少刷屏
        pass

    def _json(self, obj, code=200):
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _file(self, path):
        if path is None or not path.is_file():
            self._json({"error": "not found"}, 404)
            return
        data = path.read_bytes()
        ctype = MIME.get(path.suffix.lower(), "application/octet-stream")
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def _body(self):
        length = int(self.headers.get("Content-Length") or 0)
        if not length:
            return {}
        try:
            return json.loads(self.rfile.read(length).decode("utf-8"))
        except Exception:
            return {}

    # ---- GET
    def do_GET(self):
        path = unquote(urlparse(self.path).path)
        if path in ("/", "/index.html"):
            return self._file(WEB_DIR / "index.html")
        if path.startswith("/static/"):
            return self._file(safe_join(WEB_DIR, path[len("/static/"):]))
        if path.startswith("/audio/"):
            return self._file(safe_join(AUDIO_OUT, path[len("/audio/"):]))
        if path == "/api/status":
            return self._json(status())
        self._json({"error": "not found"}, 404)

    # ---- POST
    def do_POST(self):
        path = unquote(urlparse(self.path).path)
        data = self._body()
        try:
            if path == "/api/turn":
                return self._json(do_turn(data))

            if path == "/api/record/start":
                if REC.active:
                    return self._json({"error": "正在录音中"}, 400)
                name = "web_%s.wav" % datetime.now().strftime("%H%M%S_%f")[:-3]
                REC.start(AUDIO_IN / name)
                return self._json({"ok": True, "max_seconds": REC.max_seconds})

            if path == "/api/record/stop":
                out = REC.stop()
                rms, peak = recorder.wav_stats(out)
                # 设备选错/麦克风静音时录到的是底噪，ASR 会对着静音幻觉出一串内容
                if peak < 200:
                    return self._json(
                        {
                            "error": "没录到声音（峰值 %d/32767）。检查麦克风是否被静音、"
                            "系统声音设置里输入设备是否选对" % peak
                        },
                        400,
                    )
                return self._json({"ok": True, "audio_path": str(out), "peak": peak})

            if path == "/api/reset":
                with HISTORY["lock"]:
                    HISTORY["sessions"].clear()
                return self._json({"ok": True})

            if path == "/api/mock":
                want = bool(data.get("mock"))
                if not want and not KEY:
                    return self._json(
                        {"error": "还没填写 API Key，点右上角钥匙图标填一下"}, 400
                    )
                PIPE.mock = want
                return self._json({"ok": True, "mock": PIPE.mock})

            if path == "/api/key":
                key = (data.get("key") or "").strip()
                if not key.startswith("sk-") or len(key) < 20:
                    return self._json(
                        {"error": "Key 格式不对：应以 sk- 开头，长度不少于 20 位"}, 400
                    )
                set_key(key, bool(data.get("remember")))
                return self._json(
                    {
                        "ok": True,
                        "has_key": True,
                        "key_hint": mask_key(KEY),
                        "mock": PIPE.mock,
                    }
                )

            if path == "/api/key/clear":
                set_key("", False)
                return self._json(
                    {"ok": True, "has_key": False, "key_hint": "", "mock": PIPE.mock}
                )

            return self._json({"error": "not found"}, 404)
        except Exception as e:
            return self._json({"error": "%s: %s" % (type(e).__name__, e)}, 500)


def port_open(host, port):
    """端口上是否已经有人在监听。

    Python 的 HTTPServer 默认开 SO_REUSEADDR，Windows 下会出现"两个进程
    绑同一个端口都成功、请求随机落到其中一个"的怪事，所以必须先探一下。
    """
    s = socket.socket()
    s.settimeout(0.35)
    try:
        return s.connect_ex((host, port)) == 0
    finally:
        s.close()


def bind_server(host, ports):
    """按顺序找一个真正可用的端口，返回 (server, port)。"""
    last = None
    for p in ports:
        if port_open(host, p):
            print("  端口 %d 已被占用，换下一个" % p)
            continue
        try:
            return ThreadingHTTPServer((host, p), Handler), p
        except OSError as e:
            last = e
    raise OSError("没有可用端口（%s 全被占用）：%s" % (list(ports), last))


def main(argv=None):
    ap = argparse.ArgumentParser(description="高情商语音对话交互平台")
    ap.add_argument("--port", type=int, default=None,
                    help="指定端口；不给就自动从 8765 往后找一个空着的")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--mock", action="store_true", help="强制离线模拟")
    ap.add_argument("--open", action="store_true", help="启动后自动打开浏览器")
    args = ap.parse_args(argv)

    if args.mock:
        PIPE.mock = True
    AUDIO_IN.mkdir(parents=True, exist_ok=True)
    AUDIO_OUT.mkdir(parents=True, exist_ok=True)

    ports = [args.port] if args.port else list(range(8765, 8776))
    try:
        httpd, port = bind_server(args.host, ports)
    except OSError as e:
        print("启动失败：%s" % e)
        sys.exit(1)

    url = "http://%s:%d" % (args.host, port)
    print("=" * 58)
    print("  高情商语音对话平台")
    print("  %s" % url)
    print("  模式：%s" % ("离线模拟" if PIPE.mock else "真实调用（百炼）"))
    print("  模型：%s / %s / %s"
          % (CFG["models"]["asr"], CFG["models"]["llm"], CFG["models"]["tts"]))
    print("  对话记录：%s" % PIPE.jsonl_path)
    print("  Ctrl+C 停止")
    print("=" * 58)

    if args.open:
        threading.Timer(1.2, lambda: webbrowser.open(url)).start()

    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\n已停止")


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    main()
