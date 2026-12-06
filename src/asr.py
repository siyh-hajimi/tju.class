# -*- coding: utf-8 -*-
"""语音识别（听）：本地音频 -> 文本 + 情绪标签 + 耗时。

事实依据（2026-12 文档）：
- qwen3-asr-flash 支持 OpenAI 兼容接口与 DashScope 原生接口两种调法；
- 情绪标签在 DashScope 原生返回的
  output.choices[0].message.annotations[] 里，type="audio_info"，
  取值 surprised / neutral / happy / sad / disgusted / angry / fearful，
  默认开启、无需配置；
- 本地文件不能直接传路径，必须先转成 data URI（base64）。
"""
import base64
import mimetypes
import time
from pathlib import Path

import net

MAX_AUDIO_BYTES = 9_500_000  # 官方上限 10MB，留点余量


def _data_uri(path):
    raw = Path(path).read_bytes()
    if len(raw) > MAX_AUDIO_BYTES:
        raise ValueError(
            "音频 %s 有 %.1fMB，超过 10MB 上限，请剪短或降采样后再试"
            % (Path(path).name, len(raw) / 1e6)
        )
    mime = mimetypes.guess_type(str(path))[0] or "audio/wav"
    return "data:%s;base64,%s" % (mime, base64.b64encode(raw).decode())


def _parse_native(resp):
    message = resp["output"]["choices"][0]["message"]
    text = ""
    for item in message.get("content") or []:
        if isinstance(item, dict) and item.get("text"):
            text = item["text"]
            break
    emotion = None
    for ann in message.get("annotations") or []:
        if isinstance(ann, dict) and ann.get("emotion"):
            emotion = ann["emotion"]
            break
    language = None
    for ann in message.get("annotations") or []:
        if isinstance(ann, dict) and ann.get("language"):
            language = ann["language"]
            break
    return text, emotion, language


def _parse_openai(resp):
    message = resp["choices"][0]["message"]
    content = message.get("content")
    if isinstance(content, list):
        text = "".join(
            c.get("text", "") for c in content if isinstance(c, dict)
        )
    else:
        text = content or ""
    # 兼容接口目前不保证返回情绪标注；拿到了就用，拿不到留 None
    emotion = None
    for ann in message.get("annotations") or []:
        if isinstance(ann, dict) and ann.get("emotion"):
            emotion = ann["emotion"]
            break
    return text.strip(), emotion, None


def transcribe(audio_path, cfg, key, protocol="auto", timeout=90):
    """返回 {text, emotion, language, protocol, latency_ms}。"""
    t0 = time.perf_counter()
    uri = _data_uri(audio_path)
    ds_base = cfg["endpoints"]["dashscope"]
    native_url = ds_base + "/services/aigc/multimodal-generation/generation"
    openai_url = cfg["endpoints"]["openai"] + "/chat/completions"

    order = ["native", "openai"] if protocol == "auto" else [protocol]
    last_error = None
    for proto in order:
        try:
            if proto == "native":
                payload = {
                    "model": cfg["models"]["asr"],
                    "input": {
                        "messages": [
                            {"role": "user", "content": [{"audio": uri}]}
                        ]
                    },
                    "parameters": {"asr_options": {"enable_itn": True}},
                }
                resp = net.post_json(native_url, payload, key, timeout=timeout, tag="asr")
                text, emotion, language = _parse_native(resp)
            else:
                payload = {
                    "model": cfg["models"]["asr"],
                    "messages": [
                        {
                            "role": "user",
                            "content": [
                                {"type": "input_audio", "input_audio": {"data": uri}}
                            ],
                        }
                    ],
                    "asr_options": {"enable_itn": True},
                }
                resp = net.post_json(openai_url, payload, key, timeout=timeout, tag="asr")
                text, emotion, language = _parse_openai(resp)
            if not text:
                raise net.ApiError("识别结果为空，检查音频是否有效")
            return {
                "text": text,
                "emotion": emotion,
                "language": language,
                "protocol": proto,
                "latency_ms": int((time.perf_counter() - t0) * 1000),
            }
        except Exception as e:
            last_error = e
            if protocol != "auto":
                raise
    raise net.ApiError("ASR 两种协议都失败：%s" % last_error)


# ---------------------------------------------------------------- mock
MOCK_LINES = [
    ("这次高数又没及格，我是不是特别没用。", "sad"),
    ("明天就考试了，我一个字都没看进去。", "fearful"),
    ("我复习了好几天了，还是感觉什么都不会。", "neutral"),
    ("算了不说了，反正也考不好。", "sad"),
    ("室友都复习完了，就我还在原地踏步。", "angry"),
    ("我妈一直问我准备得怎么样，我都不敢回她。", "fearful"),
]


def transcribe_mock(audio_path=None, index=0):
    text, emotion = MOCK_LINES[index % len(MOCK_LINES)]
    time.sleep(0.15)
    return {
        "text": text,
        "emotion": emotion,
        "language": "zh",
        "protocol": "mock",
        "latency_ms": 150,
    }
