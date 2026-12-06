# -*- coding: utf-8 -*-
"""HTTP 工具：只用标准库 urllib，不依赖 requests。

所有请求都带指数退避重试；4xx（参数/鉴权错）不重试，直接抛出，
避免把"Key 写错了"伪装成"网络抖动"。
"""
import json
import time
import urllib.error
import urllib.request


class ApiError(RuntimeError):
    pass


def post_json(url, payload, api_key, timeout=60, retries=3, tag=""):
    """POST JSON，返回解析后的 dict。失败抛 ApiError。"""
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    last = None
    for attempt in range(1, retries + 1):
        req = urllib.request.Request(url, data=data, method="POST")
        req.add_header("Authorization", "Bearer " + api_key)
        req.add_header("Content-Type", "application/json")
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            detail = e.read().decode("utf-8", "ignore")[:800]
            last = ApiError("[%s] HTTP %s: %s" % (tag, e.code, detail))
            if e.code in (400, 401, 403, 404, 422):
                raise last
        except Exception as e:  # 超时、连接重置等
            last = ApiError("[%s] %s: %s" % (tag, type(e).__name__, e))
        if attempt < retries:
            time.sleep(min(2 ** attempt, 8))
    raise last


def get_bytes(url, timeout=60, retries=3):
    """下载二进制（用于把 TTS 返回的临时 URL 落到本地）。"""
    last = None
    for attempt in range(1, retries + 1):
        try:
            req = urllib.request.Request(url)
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return resp.read()
        except Exception as e:
            last = ApiError("[download] %s: %s" % (type(e).__name__, e))
            if attempt < retries:
                time.sleep(min(2 ** attempt, 8))
    raise last
