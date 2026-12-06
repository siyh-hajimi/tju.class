# -*- coding: utf-8 -*-
"""盲评导出（给成员4 用）：把两版的回复打乱、抹掉版本名，生成打分表。

  python src/export_blind.py --runs runs/a_baseline.jsonl runs/b_optimized.jsonl

产出：
  eval/blind_<时间>/blind_sheet.csv   ← 发给评分人的表（不含版本信息）
  eval/blind_<时间>/blind_key.json    ← 版本映射，评完分再打开

关键点：csv 里用"回复A / 回复B"而不是"基线 / 优化"，A/B 顺序按 (seed, 条目) 随机，
所以同一条目在不同评分人手里顺序也可能不同——这是必要开销，不是bug。
"""
import argparse
import csv
import json
import random
import sys
from datetime import datetime
from pathlib import Path

import config as appconfig


def load_records(paths):
    records = []
    for path in paths:
        p = Path(path)
        if not p.exists():
            print("  跳过不存在的文件：%s" % p)
            continue
        with p.open("r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    records.append(json.loads(line))
                except json.JSONDecodeError:
                    continue
    return records


def main():
    ap = argparse.ArgumentParser(description="生成盲评打分表")
    ap.add_argument("--runs", nargs="+", required=True, help="一个或多个 jsonl")
    ap.add_argument("--out", help="输出目录，默认 eval/blind_<时间>")
    ap.add_argument("--seed", type=int, default=42)
    args = ap.parse_args()

    cfg = appconfig.load_config()
    dims = cfg.get("eval", {}).get("dimensions", ["总体"])

    records = load_records(args.runs)
    if not records:
        sys.exit("没有读到任何记录")

    # 只保留成功的、有 item_id 的
    usable = [
        r for r in records
        if not r.get("error") and r.get("llm") and r.get("item_id")
    ]
    skipped_no_id = len(records) - len(usable)

    # (item_id, repeat) -> {mode: reply}
    groups = {}
    for r in usable:
        key = "%s#r%s" % (r["item_id"], r.get("repeat", 1))
        groups.setdefault(key, {})[r["mode"]] = r["llm"]["reply_text"]

    out_dir = (
        Path(args.out)
        if args.out
        else appconfig.ROOT / "eval" / ("blind_" + datetime.now().strftime("%m%d_%H%M"))
    )
    out_dir.mkdir(parents=True, exist_ok=True)

    pairs, mapping = [], {}
    for key, by_mode in groups.items():
        modes = sorted(by_mode)
        if len(modes) < 2:
            continue
        if len(modes) > 2:
            print("  注意：%s 有 %d 个版本，只用前两个 %s"
                  % (key, len(modes), modes[:2]))
        # 用 seed + key 做种子，保证可复现又逐条不同
        rng = random.Random("%d|%s" % (args.seed, key))
        ordered = [modes[0], modes[1]]
        rng.shuffle(ordered)
        a_mode, b_mode = ordered
        pairs.append((key, by_mode[a_mode], by_mode[b_mode]))
        mapping[key] = {"A": a_mode, "B": b_mode}

    if not pairs:
        sys.exit("没有找到可比对的两版记录（先跑 run_batch --modes baseline,optimized）")

    pairs.sort(key=lambda x: x[0])

    header = ["item_id", "repeat", "序号", "回复A", "回复B"]
    header += ["A_" + d for d in dims] + ["B_" + d for d in dims]
    header += ["A_总评", "B_总评", "备注"]

    sheet_path = out_dir / "blind_sheet.csv"
    with sheet_path.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(header)
        for i, (key, a_text, b_text) in enumerate(pairs, start=1):
            item_id, _, rep = key.partition("#r")
            row = [item_id, rep, i, a_text, b_text]
            row += [""] * (len(dims) * 2 + 3)
            w.writerow(row)

    key_path = out_dir / "blind_key.json"
    key_path.write_text(
        json.dumps(
            {
                "seed": args.seed,
                "created_at": datetime.now().astimezone().isoformat(timespec="seconds"),
                "dimensions": dims,
                "scale": cfg.get("eval", {}).get("scale", 5),
                "sources": [str(p) for p in args.runs],
                "pairs": mapping,
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    print("=" * 60)
    print("生成 %d 组盲评对比" % len(pairs))
    if skipped_no_id:
        print("（另有 %d 条记录没有 item_id，无法配对已跳过）" % skipped_no_id)
    print("打分表：%s" % sheet_path)
    print("版本映射：%s   ← 评完分之前不要给评分人看" % key_path)
    print("\n评分维度（可在 config.json 的 eval.dimensions 里改）：%s" % "、".join(dims))
    print("评分说明：只发 blind_sheet.csv；每人独立打分；A/B 顺序已打乱。")


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    main()
