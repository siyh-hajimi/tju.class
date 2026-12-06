# -*- coding: utf-8 -*-
"""音色试听：同一句安慰话用不同音色各合成一遍，5 分钟选定音色（服务进阶⑥）。

  python src/voice_audition.py
  python src/voice_audition.py --voices Cherry,Serena,Ethan
  python src/voice_audition.py --mode baseline   # 用哪个 profile 的音色配置打底

产出的 wav 在 audio/output/audition/ 里，按音色名命名，直接双击听。
某个音色报错多半是名字不在当前模型的音色表里——删掉它重跑就行，
音色名以控制台文档的"支持的音色"列表为准。
"""
import argparse
import sys

import config as appconfig
import tts

# 候选音色；不在模型音色表里的会报错，按提示删掉即可
DEFAULT_VOICES = ["Cherry", "Serena", "Ethan", "Chelsie", "Dylan", "Jada"]

DEFAULT_TEXT = "这真挺难受的，换做我也会很失落。想先说说，还是一起看看接下来怎么办？"


def main():
    ap = argparse.ArgumentParser(description="同一句话试听多个音色")
    ap.add_argument("--text", default=DEFAULT_TEXT)
    ap.add_argument("--voices", default=",".join(DEFAULT_VOICES))
    ap.add_argument("--mock", action="store_true")
    ap.add_argument("--live", action="store_true")
    args = ap.parse_args()

    cfg = appconfig.load_config()
    key = appconfig.api_key()
    mock = args.mock or (not args.live and not key)
    voices = [v.strip() for v in args.voices.split(",") if v.strip()]

    out_dir = appconfig.AUDIO_OUT / "audition"
    out_dir.mkdir(parents=True, exist_ok=True)

    print("试听句：%s" % args.text)
    print("共 %d 个音色%s\n" % (len(voices), "（离线模拟，音频是静音）" if mock else ""))

    ok, failed = [], []
    for voice in voices:
        path = out_dir / voice
        try:
            if mock:
                res = tts.synthesize_mock(args.text, path, voice)
            else:
                res = tts.synthesize(args.text, cfg, key, path, voice)
            ok.append(voice)
            print("  ✓ %-10s -> %s" % (voice, res["audio_path"]))
        except Exception as e:
            failed.append(voice)
            print("  ✗ %-10s %s" % (voice, str(e)[:120]))

    print("\n成功 %d 个，失败 %d 个" % (len(ok), len(failed)))
    if failed:
        print("失败音色：%s（多半不在音色表里，删掉重跑）" % ", ".join(failed))
    if ok:
        print("音频目录：%s" % out_dir)
        print("听完把选定的音色写进 config.json 对应 profile 的 voice 字段。")


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    main()
