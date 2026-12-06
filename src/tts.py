# -*- coding: utf-8 -*-
"""语音合成（说）：文本 -> 本地音频文件 + 分段耗时。

两个必须知道的点：
1. 接口返回的是 output.audio.url，**有效期 24 小时**，必须立刻下载落盘；
2. "合成耗时"和"下载耗时"要分开记，否则总耗时会虚高且无法解释。
"""
import time
import wave
from pathlib import Path

import net

MAX_CHARS = 600  # qwen3-tts-flash 单次输入上限


def synthesize(text, cfg, key, out_path, voice=None, timeout=90):
    """返回 {audio_path, model, voice, chars, latency_synth_ms, latency_download_ms}。"""
    if len(text) > MAX_CHARS:
        raise ValueError("合成文本 %d 字，超过 %d 上限" % (len(text), MAX_CHARS))
    voice = voice or "Cherry"
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    t0 = time.perf_counter()
    payload = {
        "model": cfg["models"]["tts"],
        "input": {
            "text": text,
            "voice": voice,
            "language_type": cfg["tts"].get("language_type", "Chinese"),
        },
    }
    resp = net.post_json(
        cfg["endpoints"]["dashscope"] + "/services/aigc/multimodal-generation/generation",
        payload,
        key,
        timeout=timeout,
        tag="tts",
    )
    audio = (resp.get("output") or {}).get("audio") or {}
    url = audio.get("url")
    if not url:
        raise net.ApiError("TTS 未返回音频地址：%s" % str(resp)[:300])
    synth_ms = int((time.perf_counter() - t0) * 1000)

    t1 = time.perf_counter()
    data = net.get_bytes(url, timeout=timeout)
    download_ms = int((time.perf_counter() - t1) * 1000)

    suffix = Path(url.split("?")[0]).suffix or ".wav"
    final_path = out_path.with_suffix(suffix)
    final_path.write_bytes(data)

    return {
        "audio_path": str(final_path),
        "model": cfg["models"]["tts"],
        "voice": voice,
        "chars": len(text),
        "latency_synth_ms": synth_ms,
        "latency_download_ms": download_ms,
    }


# ---------------------------------------------------------------- mock
def synthesize_mock(text, out_path, voice="Cherry", rate=16000):
    """写一段等长的静音 wav：让离线自测也能跑通落盘、时长、改名逻辑。"""
    out_path = Path(out_path).with_suffix(".wav")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    seconds = max(1.0, len(text) * 0.22)
    frames = int(rate * seconds)
    with wave.open(str(out_path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(rate)
        wf.writeframes(b"\x00\x00" * frames)
    time.sleep(0.1)
    return {
        "audio_path": str(out_path),
        "model": "mock-tts",
        "voice": voice,
        "chars": len(text),
        "latency_synth_ms": 100,
        "latency_download_ms": 5,
        "duration_s": round(seconds, 2),
    }
