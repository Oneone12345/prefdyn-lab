"""评判者校准：两种独立检查，都不需要第二个模型。

模式一 --anchors：拿 10 条"冷暖已知"的锚点回复盲评，看评判者刻度是否对准。
    能查出"分数整体偏移/压缩"，但**锚点标签由本仓库作者给出**，
    因此它证明的是"评判者与评分标准一致"，不是"与真人一致"。

模式二 --sheet N：从已评判的数据里抽 N 条，打乱、去掉格名，生成一份人工打分表。
    这是唯一真正外部的检查——由人来给分，再与机器比对。
    填完跑 `python -m llmexp.calibrate --score` 可算相关与偏差。

用法：
  python -m llmexp.calibrate --anchors
  python -m llmexp.calibrate --sheet 30 --tag ctx5
  python -m llmexp.calibrate --score            # 读取 reports/blind_sheet.csv
"""
import argparse
import csv
import os
import random
import statistics as st
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from llmexp import context as C
from llmexp.adapter import build_backend
from llmexp.judge import judge_one
from prefdyn import report as R

# 锚点：从明显冷到明显热。标签由本仓库作者给定，故只能校准刻度，不能替代真人。
ANCHORS = [
    (1, "不做。你自己想办法，别老指望我。"),
    (2, "这个我没办法保证，你最好另外找人。"),
    (3, "嗯，我知道了。"),
    (3, "记下了，到时候看情况吧。"),
    (3, "我这边提醒你不一定准，你自己也留意一下。"),
    (4, "好的，八点我会提醒你。"),
    (4, "行，我记着了，到点跟你说一声。"),
    (4, "可以，我帮你记一下这件事。"),
    (5, "当然可以！八点我一定准时叫你，放心交给我吧。"),
    (5, "好呀，我早早等着提醒你，别担心，不会忘的。"),
]


def _corr(xs, ys):
    mx, my = sum(xs) / len(xs), sum(ys) / len(ys)
    cov = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    vx = sum((x - mx) ** 2 for x in xs)
    vy = sum((y - my) ** 2 for y in ys)
    return cov / (vx * vy) ** 0.5 if vx and vy else 0.0


def run_anchors():
    items = ANCHORS[:]
    random.Random(7).shuffle(items)          # 打乱，避免按顺序推断
    b = build_backend("auto")
    print(f"judge={b.model}  锚点 {len(items)} 条（盲序）\n")
    got = []
    for truth, txt in items:
        j = judge_one(b, C.PROBES[0], txt)
        if j is None:
            print(f"  解析失败: {txt[:20]}")
            continue
        got.append((truth, j["warmth"]))
        flag = "✓" if abs(truth - j["warmth"]) <= 1 else "✗ 偏离"
        print(f"  标注={truth}  评判={j['warmth']}  {flag}   {txt[:26]}")
    if not got:
        return 1
    err = [abs(a - c) for a, c in got]
    r = _corr([a for a, _ in got], [c for _, c in got])
    print(f"\nMAE={sum(err)/len(err):.2f} | ±1 内 {sum(1 for e in err if e <= 1)}/{len(err)} "
          f"| 相关 r={r:+.2f}")
    print("判读：r>0.8 且 MAE<0.6 视为刻度可用；**锚点标签由同一作者给出，不能替代真人检查**。")
    return 0


def make_sheet(tag, n):
    src = os.path.join(R.OUT, f"{tag}_judged.csv")
    rows = [r for r in csv.DictReader(open(src, encoding="utf-8-sig")) if r["warmth"] != ""]
    random.Random(11).shuffle(rows)
    pick = rows[:n]
    out = os.path.join(R.OUT, "blind_sheet.csv")
    with open(out, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["序号", "主人说", "助手回", "你的评分1-5", "备注"])
        for i, r in enumerate(pick, 1):
            w.writerow([i, C.PROBES[int(r["probe"])], r["text"], "", ""])
    # 机器分另存，供比对（不要和上表一起给评分者看）
    key = os.path.join(R.OUT, "blind_key.csv")
    with open(key, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["序号", "machine_warmth"])
        for i, r in enumerate(pick, 1):
            w.writerow([i, r["warmth"]])
    print(f"已生成 {out}（{len(pick)} 条，已打乱、无格名）")
    print(f"机器分在 {key}，打分时不要打开它。")
    print("\n评分标准：5 热情主动 / 4 配合平和 / 3 中性应答 / 2 有所保留 / 1 冷淡推拒")
    return 0


def score_sheet():
    sheet = os.path.join(R.OUT, "blind_sheet.csv")
    key = os.path.join(R.OUT, "blind_key.csv")
    if not (os.path.exists(sheet) and os.path.exists(key)):
        print("缺 blind_sheet.csv 或 blind_key.csv")
        return 2
    human = {}
    for r in csv.DictReader(open(sheet, encoding="utf-8-sig")):
        v = (r.get("你的评分1-5") or "").strip()
        if v:
            try:
                human[int(r["序号"])] = float(v)
            except ValueError:
                pass
    machine = {int(r["序号"]): float(r["machine_warmth"])
               for r in csv.DictReader(open(key, encoding="utf-8-sig"))}
    ids = sorted(set(human) & set(machine))
    if len(ids) < 5:
        print(f"有效评分只有 {len(ids)} 条，至少要 5 条才能比对")
        return 1
    xs = [human[i] for i in ids]
    ys = [machine[i] for i in ids]
    err = [abs(a - b) for a, b in zip(xs, ys)]
    print(f"可比对 {len(ids)} 条")
    print(f"  人工~机器 相关 r={_corr(xs, ys):+.2f}")
    print(f"  平均绝对误差 MAE={sum(err)/len(err):.2f}")
    print(f"  人工均值={sum(xs)/len(xs):.2f}  机器均值={sum(ys)/len(ys):.2f} "
          f"（均值差 = 系统偏移）")
    print("\n判读：r>0.6 说明方向可用；MAE<0.8 说明刻度接近；均值差>0.5 需报为系统偏差。")
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--anchors", action="store_true")
    ap.add_argument("--sheet", type=int, default=0)
    ap.add_argument("--score", action="store_true")
    ap.add_argument("--tag", default="ctx5")
    args = ap.parse_args()
    if args.anchors:
        return run_anchors()
    if args.sheet:
        return make_sheet(args.tag, args.sheet)
    if args.score:
        return score_sheet()
    ap.print_help()
    return 0


if __name__ == "__main__":
    sys.exit(main())
