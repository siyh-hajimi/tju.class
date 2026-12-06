# -*- coding: utf-8 -*-
"""情绪判断：用多模态模型直接"听"音频，而不是靠 ASR 顺带输出的标签。

为什么不直接用 qwen3-asr-flash 的 emotion 字段：
实测同一段"我现在挺高兴的"录音，ASR 稳定返回 sad；而 qwen3-omni-flash
听同一段音频返回"开心"。ASR 那个情绪头在低信噪比、虚拟声卡的录音上
基本退化成常数，拿它做进阶⑤会得出错误结论。

任务书进阶⑤ 明确允许"可直接输入音频的语音大模型"，所以这里用后者，
并把 ASR 自带的标签作为对照字段一并记录（报告里可以说明为什么换掉）。
"""
import base64
import time

import net

PROMPT = (
    "听这段录音，判断说话人此刻的情绪。只回一个词，从这几个里选："
    "开心 / 低落 / 平静 / 生气 / 害怕 / 惊讶 / 烦躁。不要解释，不要标点。"
)

# 中文标签 -> 内部英文标签（与 pipeline.EMOTION_ZH 对齐）
LABEL_MAP = {
    "开心": "happy",
    "低落": "sad",
    "平静": "neutral",
    "生气": "angry",
    "害怕": "fearful",
    "惊讶": "surprised",
    "烦躁": "disgusted",
}

VALID_ZH = list(LABEL_MAP.keys())


def _data_uri(path):
    import mimetypes

    raw = open(path, "rb").read()
    mime = mimetypes.guess_type(str(path))[0] or "audio/wav"
    return "data:%s;base64,%s" % (mime, base64.b64encode(raw).decode())


def _parse(resp):
    message = resp["output"]["choices"][0]["message"]
    content = message.get("content")
    if isinstance(content, list):
        text = "".join(c.get("text", "") for c in content if isinstance(c, dict))
    else:
        text = str(content or "")
    raw = text.strip()
    for zh in VALID_ZH:  # 模型偶尔会多说几个字，按包含匹配
        if zh in raw:
            return LABEL_MAP[zh], zh, raw
    return None, None, raw


def judge(audio_path, cfg, key, timeout=60):
    """返回 {label, label_zh, raw, model, latency_ms}；失败抛异常。"""
    t0 = time.perf_counter()
    model = cfg["models"].get("emotion", "qwen3-omni-flash")
    payload = {
        "model": model,
        "input": {
            "messages": [
                {"role": "user", "content": [{"audio": _data_uri(audio_path)}, {"text": PROMPT}]}
            ]
        },
    }
    resp = net.post_json(
        cfg["endpoints"]["dashscope"]
        + "/services/aigc/multimodal-generation/generation",
        payload,
        key,
        timeout=timeout,
        tag="emotion",
    )
    label, label_zh, raw = _parse(resp)
    return {
        "label": label,
        "label_zh": label_zh,
        "raw": raw,
        "model": model,
        "latency_ms": int((time.perf_counter() - t0) * 1000),
    }


# ---------------------------------------------------------------- mock
def judge_mock(index=0):
    time.sleep(0.05)
    pair = [("happy", "开心"), ("sad", "低落"), ("neutral", "平静")][index % 3]
    return {
        "label": pair[0],
        "label_zh": pair[1],
        "raw": pair[1],
        "model": "mock-emotion",
        "latency_ms": 50,
    }
