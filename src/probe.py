# -*- coding: utf-8 -*-
"""接口体检：拿到 Key 之后先跑这个，确认三件事都能通、返回结构长什么样。

  python src/probe.py
  python src/probe.py --audio audio/input/demo.wav

它不做业务逻辑，只回答三个问题：
  1. ASR 能不能识别出文本？情绪标签（emotion）到底有没有？
  2. LLM 能不能返回回复？
  3. TTS 能不能拿到音频地址并下载下来？
"""
import argparse
import json
import sys

import asr
import config as appconfig
import llm
import tts


def main():
    ap = argparse.ArgumentParser(description="百炼三接口体检")
    ap.add_argument("--audio", help="用于测 ASR 的音频文件")
    args = ap.parse_args()

    cfg = appconfig.load_config()
    key = appconfig.api_key()
    if not key:
        sys.exit("没读到 DASHSCOPE_API_KEY。在项目根目录建 .env，写入：\n"
                 "DASHSCOPE_API_KEY=sk-你的key")

    print("模型：ASR=%s  LLM=%s  TTS=%s\n"
          % (cfg["models"]["asr"], cfg["models"]["llm"], cfg["models"]["tts"]))
    results = {}

    # ---- 1. ASR
    if args.audio:
        print("[1/3] 语音识别 ...")
        try:
            res = asr.transcribe(args.audio, cfg, key)
            print("      文本：%s" % res["text"])
            print("      情绪：%s" % res["emotion"])
            print("      协议：%s（%d ms）" % (res["protocol"], res["latency_ms"]))
            if not res["emotion"]:
                print("      ⚠ 没拿到情绪标签：进阶⑤要用的字段，需要换原生协议再试")
            results["asr"] = "OK"
        except Exception as e:
            print("      ✗ 失败：%s" % e)
            results["asr"] = "FAIL"
    else:
        print("[1/3] 语音识别 ... 跳过（没给 --audio；先录一段：python src/record.py）")

    # ---- 2. LLM
    print("[2/3] 对话大模型 ...")
    try:
        messages = llm.build_messages(
            "你是一个简短回应的助手。", [], "用一句话打个招呼。"
        )
        res = llm.chat(messages, cfg, key)
        print("      回复：%s" % res["text"])
        print("      token：%s -> %s（%d ms）"
              % (res["tokens_in"], res["tokens_out"], res["latency_ms"]))
        results["llm"] = "OK"
    except Exception as e:
        print("      ✗ 失败：%s" % e)
        results["llm"] = "FAIL"

    # ---- 3. TTS
    print("[3/3] 语音合成 ...")
    try:
        out = appconfig.AUDIO_OUT / "probe"
        res = tts.synthesize("你好，我在。", cfg, key, out)
        print("      音频：%s" % res["audio_path"])
        print("      耗时：合成 %d ms + 下载 %d ms"
              % (res["latency_synth_ms"], res["latency_download_ms"]))
        results["tts"] = "OK"
    except Exception as e:
        print("      ✗ 失败：%s" % e)
        results["tts"] = "FAIL"

    print("\n" + "=" * 50)
    print(json.dumps(results, ensure_ascii=False))
    if all(v == "OK" for v in results.values()):
        print("三项全通，可以跑真实链路了：")
        print("  python src/run_one.py --audio audio/input/demo.wav --mode both --play")
    else:
        print("有失败项，先排查再往下走。")


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    main()
