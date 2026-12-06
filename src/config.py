# -*- coding: utf-8 -*-
"""配置与环境变量加载。项目根目录 = src 的上一级。"""
import hashlib
import json
import os
import sys
from pathlib import Path


def _resolve_root():
    """打包成 exe 后，资源可能在 _MEIPASS 里，也可能放在 exe 同级目录。

    规则：exe 旁边如果有 config.json，就用外部目录（这样还能改提示词）；
    否则用打包进来的副本。
    """
    if getattr(sys, "frozen", False):
        exe_dir = Path(sys.executable).resolve().parent
        if (exe_dir / "config.json").exists():
            return exe_dir
        return Path(getattr(sys, "_MEIPASS", exe_dir))
    return Path(__file__).resolve().parents[1]


ROOT = _resolve_root()
RUNS_DIR = ROOT / "runs"
AUDIO_IN = ROOT / "audio" / "input"
AUDIO_OUT = ROOT / "audio" / "output"


def load_env():
    """读项目根目录的 .env（每行 KEY=VALUE），不覆盖已有环境变量。

    没有 .env 也不报错——有人习惯直接在终端 export。
    """
    path = ROOT / ".env"
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def api_key():
    load_env()
    return os.getenv("DASHSCOPE_API_KEY", "").strip()


def load_config():
    return json.loads((ROOT / "config.json").read_text(encoding="utf-8"))


def resolve(rel_path):
    """相对路径按项目根目录解析。"""
    p = Path(rel_path)
    return p if p.is_absolute() else (ROOT / p)


def sha1_of_file(path, n=12):
    """提示词指纹：报告里证明'两版只差提示词'的直接证据。"""
    try:
        return hashlib.sha1(Path(path).read_bytes()).hexdigest()[:n]
    except OSError:
        return "missing"


def ensure_dirs():
    for d in (RUNS_DIR, AUDIO_IN, AUDIO_OUT):
        d.mkdir(parents=True, exist_ok=True)
