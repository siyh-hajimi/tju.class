# -*- coding: utf-8 -*-
"""对话大模型（想）：走百炼 OpenAI 兼容接口，qwen-plus / qwen-flash 均可。"""
import time

import net


def chat(messages, cfg, key, timeout=90):
    """返回 {text, model, temperature, tokens_in, tokens_out, latency_ms}。"""
    t0 = time.perf_counter()
    payload = {
        "model": cfg["models"]["llm"],
        "messages": messages,
        "temperature": cfg["llm"]["temperature"],
        "max_tokens": cfg["llm"]["max_tokens"],
    }
    resp = net.post_json(
        cfg["endpoints"]["openai"] + "/chat/completions",
        payload,
        key,
        timeout=timeout,
        tag="llm",
    )
    text = (resp["choices"][0]["message"].get("content") or "").strip()
    usage = resp.get("usage") or {}
    return {
        "text": text,
        "model": cfg["models"]["llm"],
        "temperature": cfg["llm"]["temperature"],
        "tokens_in": usage.get("prompt_tokens"),
        "tokens_out": usage.get("completion_tokens"),
        "latency_ms": int((time.perf_counter() - t0) * 1000),
    }


def build_messages(system_prompt, history, user_text):
    """history 是 [{'role':'user'|'assistant','content':...}] 的列表。"""
    messages = [{"role": "system", "content": system_prompt}]
    messages.extend(history or [])
    messages.append({"role": "user", "content": user_text})
    return messages


# ---------------------------------------------------------------- mock
# mock 也要让两版"看得出差别"，否则离线自测验证不了对比逻辑。
_MOCK = {
    "baseline": [
        "多做题就好了，下次加油。",
        "考试前不要太紧张，放松心态，正常发挥就行。",
        "建议你制定一个复习计划，把重点章节过一遍，提高效率。",
    ],
    "optimized": [
        "这真挺难受的，换做我也会很失落。想先说说，还是一起看看接下来怎么办？",
        "听出来你这几天一直在硬撑。要不先别急着看错题，跟我说说最卡的是哪一章？",
        "复习了还觉得不会，那种感觉确实很磨人。你更想先吐槽一下，还是我陪你排个明天的小计划？",
    ],
}


def chat_mock(user_text, mode, history=None, emotion=None):
    time.sleep(0.2)
    pool = _MOCK.get("optimized" if mode != "baseline" else "baseline")
    # 用输入长度选一条，保证同一句输入稳定复现，便于排查
    idx = len(user_text) % len(pool)
    text = pool[idx]
    return {
        "text": text,
        "model": "mock-llm",
        "temperature": 0.0,
        "tokens_in": len(user_text),
        "tokens_out": len(text),
        "latency_ms": 200,
    }
