# -*- coding: utf-8 -*-
"""单条演示入口：一段录音/一句话走完整条链路（听 -> 想 -> 说）。

  # 离线自测（不需要 Key）
  python src/run_one.py --mock --text "这次高数又没及格" --mode both

  # 真实调用，同一段录音跑两版对比
  python src/run_one.py --audio audio/input/demo.wav --mode both --play

  # 现场演示：录音 -> 听 -> 想 -> 说
  python src/run_one.py --record --mode both --play

  # 多轮（进阶⑦）
  python src/run_one.py --text "这次高数没及格" --turns 3
"""
import argparse
import sys

import config as appconfig
import record as recorder
from pipeline import Pipeline


def banner(turn, mode, desc=""):
    print("\n" + "-" * 60)
    print("第 %d 轮   版本：%s %s" % (turn, mode, desc))
    print("-" * 60)


def main():
    ap = argparse.ArgumentParser(description="跑一条完整语音链路")
    ap.add_argument("--mode", default="optimized",
                    help="baseline / optimized / optimized_emo / both")
    ap.add_argument("--text", help="直接给文本，跳过语音识别")
    ap.add_argument("--audio", help="给一段音频文件")
    ap.add_argument("--record", action="store_true", help="现场录音")
    ap.add_argument("--turns", type=int, default=1, help="轮数")
    ap.add_argument("--mock", action="store_true", help="强制离线模拟")
    ap.add_argument("--live", action="store_true", help="强制真实调用")
    ap.add_argument("--no-tts", action="store_true", help="不合成语音（只看文本）")
    ap.add_argument("--play", action="store_true", help="合成完自动播放")
    ap.add_argument("--tag", default="demo")
    args = ap.parse_args()

    cfg = appconfig.load_config()
    key = appconfig.api_key()
    mock = args.mock or (not args.live and not key)
    if mock:
        print(">>> 离线模拟模式（没有 DASHSCOPE_API_KEY 或加了 --mock）")
        print(">>> 拿到 Key 后写进 .env，去掉 --mock 就是真实调用")
    else:
        print(">>> 真实调用：%s / %s / %s"
              % (cfg["models"]["asr"], cfg["models"]["llm"], cfg["models"]["tts"]))

    modes = ["baseline", "optimized"] if args.mode == "both" else [args.mode]
    for m in modes:
        if m not in cfg["profiles"]:
            sys.exit("没有版本 %r，config.json 里可选：%s"
                     % (m, ", ".join(cfg["profiles"])))

    pipe = Pipeline(cfg, mock=mock, run_tag=args.tag)
    do_tts = not args.no_tts
    history = {m: [] for m in modes}
    turn = 0

    def handle(mode, rec, turn_no):
        banner(turn_no, mode, cfg["profiles"][mode].get("desc", ""))
        print(Pipeline.describe(rec))
        if not rec.get("error") and rec.get("llm"):
            user_text = rec["input"]["asr_text"]
            history[mode].append({"role": "user", "content": user_text})
            history[mode].append(
                {"role": "assistant", "content": rec["llm"]["reply_text"]}
            )
        return rec

    try:
        # ---- 情形一：现场录音，可多轮
        if args.record:
            for i in range(args.turns):
                out = appconfig.AUDIO_IN / ("%s_%02d.wav" % (pipe.run_id[-6:], i + 1))
                print("\n第 %d 轮录音" % (i + 1))
                recorder.record(str(out), seconds=8, interactive=True)
                _rms, peak = recorder.wav_stats(out)
                if peak < 200:
                    print("  ⚠ 这段录音峰值只有 %d/32767，基本没声音——"
                          "识别结果会是乱码，检查麦克风后重录" % peak)
                res = pipe.listen(str(out))
                print("  识别：%s   情绪：%s" % (res["text"], res.get("emotion")))
                for mode in modes:
                    rec = pipe.run_turn(
                        mode, audio_path=str(out), input_override=res,
                        do_tts=do_tts, play=args.play, history=history[mode],
                        turn_id=i + 1,
                    )
                    handle(mode, rec, i + 1)

        # ---- 情形二：给音频文件；只识别一次，两版共用同一结果
        elif args.audio:
            res = pipe.listen(args.audio)
            print("\n  识别：%s" % res["text"])
            print("  情绪：%s（协议：%s）" % (res.get("emotion") or "—",
                                              res.get("protocol")))
            for mode in modes:
                rec = pipe.run_turn(
                    mode, audio_path=args.audio, input_override=res,
                    do_tts=do_tts, play=args.play, history=history[mode],
                    turn_id=1,
                )
                handle(mode, rec, 1)

        # ---- 情形三：敲字，可多轮
        else:
            while turn < args.turns:
                turn += 1
                if args.text and turn == 1:
                    user_text = args.text
                    print("\n你说：%s" % user_text)
                elif args.text:
                    break
                else:
                    try:
                        user_text = input("\n你说：").strip()
                    except (EOFError, KeyboardInterrupt):
                        break
                    if not user_text:
                        break
                for mode in modes:
                    rec = pipe.run_turn(
                        mode, text=user_text, do_tts=do_tts,
                        play=args.play, history=history[mode], turn_id=turn,
                    )
                    handle(mode, rec, turn)

    except KeyboardInterrupt:
        print("\n已中断。")
    finally:
        print("\n对话记录：%s" % pipe.jsonl_path)
        print("每一轮一行 JSON，字段说明见 README 的「数据契约」。")


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    main()
