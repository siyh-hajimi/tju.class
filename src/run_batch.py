# -*- coding: utf-8 -*-
"""批量入口（给成员4 跑测试集用）：CSV -> 每句每版一条 JSONL。

  python src/run_batch.py --testset testset/testset_v1.csv --limit 4 --mock
  python src/run_batch.py --testset testset/testset_v1.csv --modes baseline,optimized
  python src/run_batch.py --testset testset/testset_v1.csv --repeat 3 --tts

默认不合成语音（--tts 才开）：评测看的是回复文本，合成 60 条音频既慢又费额度。
"""
import argparse
import csv
import statistics
import sys
from pathlib import Path

import config as appconfig
from pipeline import Pipeline


def load_testset(path):
    rows = []
    with open(path, "r", encoding="utf-8-sig", newline="") as f:
        for i, row in enumerate(csv.DictReader(f), start=1):
            clean = {(k or "").strip(): (v or "").strip() for k, v in row.items()}
            if not any(clean.values()):
                continue
            item_id = clean.get("id") or "R%03d" % i
            rows.append(
                {
                    "id": item_id,
                    "text": clean.get("text") or None,
                    "audio": clean.get("audio") or None,
                    "note": clean.get("note") or "",
                    "category": clean.get("category") or "",
                }
            )
    return rows


def main():
    ap = argparse.ArgumentParser(description="批量跑测试集")
    ap.add_argument("--testset", default="testset/testset_v1.csv")
    ap.add_argument("--modes", default="baseline,optimized")
    ap.add_argument("--repeat", type=int, default=1, help="每句每版重复几次（看稳定性）")
    ap.add_argument("--limit", type=int, default=0, help="只跑前 N 条，调试用")
    ap.add_argument("--tts", action="store_true", help="同时合成语音（默认关）")
    ap.add_argument("--mock", action="store_true")
    ap.add_argument("--live", action="store_true")
    ap.add_argument("--tag", default="batch")
    args = ap.parse_args()

    cfg = appconfig.load_config()
    key = appconfig.api_key()
    mock = args.mock or (not args.live and not key)
    modes = [m.strip() for m in args.modes.split(",") if m.strip()]
    for m in modes:
        if m not in cfg["profiles"]:
            sys.exit("没有版本 %r，config.json 里可选：%s"
                     % (m, ", ".join(cfg["profiles"])))

    testset = appconfig.resolve(args.testset)
    if not testset.exists():
        sys.exit("找不到测试集：%s" % testset)
    rows = load_testset(testset)
    if args.limit:
        rows = rows[: args.limit]
    if not rows:
        sys.exit("测试集是空的")

    print(">>> %s模式　测试集：%s（%d 条）　版本：%s　重复：%d"
          % ("离线模拟" if mock else "真实调用", testset.name, len(rows),
             "+".join(modes), args.repeat))
    if mock:
        print(">>> 现在的结果是假数据，只能验证流程，不能当评测结论\n")

    pipe = Pipeline(cfg, mock=mock, run_tag=args.tag)
    ok, failed, latencies = 0, [], []
    total = len(rows) * len(modes) * max(1, args.repeat)
    done = 0

    for row in rows:
        if not row["text"] and not row["audio"]:
            print("  [跳过] %s 既没有 text 也没有 audio" % row["id"])
            continue
        override = None
        if row["audio"] and not row["text"]:
            try:
                override = pipe.listen(str(appconfig.resolve(row["audio"])))
            except Exception as e:
                print("  [失败] %s 识别出错：%s" % (row["id"], e))
                failed.append(row["id"])
                continue
        for mode in modes:
            for rep in range(1, max(1, args.repeat) + 1):
                done += 1
                rec = pipe.run_turn(
                    mode,
                    text=row["text"],
                    audio_path=row["audio"] or None,
                    input_override=override,
                    item_id=row["id"],
                    repeat=rep,
                    do_tts=args.tts,
                    session_id=row["id"],
                    turn_id=rep,
                    meta={"category": row["category"], "note": row["note"]},
                )
                if rec.get("error"):
                    failed.append("%s/%s/r%d" % (row["id"], mode, rep))
                    print("  [%d/%d] %s %s r%d  失败：%s"
                          % (done, total, row["id"], mode, rep, rec["error"]))
                else:
                    ok += 1
                    latencies.append(rec["latency_ms"]["total"])
                    print("  [%d/%d] %s %-9s r%d  %5dms  %2d字  %s"
                          % (done, total, row["id"], mode, rep,
                             rec["latency_ms"]["total"],
                             rec["llm"]["reply_chars"],
                             rec["llm"]["reply_text"][:28].replace("\n", " ")))

    print("\n" + "=" * 60)
    print("成功 %d 条，失败 %d 条" % (ok, len(failed)))
    if failed:
        print("失败清单：%s" % ", ".join(failed))
    if latencies:
        print("端到端耗时：中位数 %d ms，均值 %d ms，最大 %d ms"
              % (statistics.median(latencies),
                 statistics.mean(latencies), max(latencies)))
    print("对话记录：%s" % pipe.jsonl_path)

    # 规模提醒：任务书里"测试规模够不够支撑结论"是要写进报告的
    if len(rows) < 20:
        print("提醒：测试集只有 %d 条，正式评测建议扩充到 30 条以上再下结论。" % len(rows))
    print("下一步：python src/export_blind.py --runs \"%s\"" % pipe.jsonl_path)
    print("（同一份记录里已经有两个版本，直接传进去就能生成盲评表）")


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    main()
