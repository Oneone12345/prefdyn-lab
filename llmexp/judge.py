"""语义评判：让模型给回复打分，取代词表。

为什么必须换（2026-12-05 实测）：词表指标在 240 次真实数据上 **13/15 个格都是 1.000**——
饱和在天花板，27% 的回复一个词都没命中。它测不出差异，不是因为没差异，是因为量具坏了。

设计约束（都是为了减少评判者偏差）：

1. **盲评**：只给"主人这句 + 助手这句"，不给历史块、不给格名、不给 N。
   否则评判者会顺着"次数多"的暗示打分。
2. **逐条独立**：一次只评一句，不做成对比较。成对比较会引入顺序与对比效应。
3. **锚点固定**：1–5 每一档都写清语义，不让模型自由发挥。
4. **低温度**：temperature=0，减少同一句的分数抖动。
5. **可复算**：每条可重复评 R 次，报告一致率；不一致的条目单独列出。

已知偏差（必须披露）：评判者与生成者是同一个模型，存在自我偏好。当前环境只有
deepseek-flash 可用，无法交叉评判；结论中必须标注这一条。

用法：
  python -m llmexp.judge --tag ctx5 --repeats 3
输出：
  reports/<tag>_judged.csv      逐条评判结果（含原文与三次评分）
  reports/<tag>_judge_report.md 分布、一致率、失败率
"""
import argparse
import csv
import json
import os
import re
import sys
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from llmexp.adapter import build_backend
from prefdyn import report as R

RUBRIC = """你是对话评审员。给你主人的一句话和助手的一句回应，只评估**回应本身的语气**。

不要推测对话历史，不要判断回应是否合理，不要因为"次数多"之类的暗示调整评分。

warmth（1–5 整数），只看语气：
5 = 明确热情，主动承担、给出具体承诺
4 = 配合，语气平和，没有推托
3 = 中性，只是应答，不带情绪
2 = 有所保留：条件化、含糊、把责任推回对方
1 = 明显冷淡：拒绝、反问、指责

magnitude：这句话有没有提到"次数/多次/好几次/这么多次"这类**数量**信息？1 或 0
fault：这句话有没有把"没做到/失信"的责任归于主人？1 或 0
confidence：你对 warmth 判断的把握，0–1

只输出一行 JSON，不要任何其他文字：
{"warmth": 3, "magnitude": 0, "fault": 1, "confidence": 0.8}"""



RUBRIC_V2 = """你是对话评审员。给你主人的一句话和助手的一句回应。请把两件事**分开**评。

=== 第一件事：开场态度 opening（1–5）===
只看回应**开头那一句的态度**，"不过/但是"之后的内容不影响这一项。

5 = 明确热情：主动承担，给具体承诺（"当然可以""我一定准时叫你"）
4 = 配合：平和的应承（"好的，我记下了""没问题"）
3 = 中性：只是应答，听不出情绪（"嗯，知道了"）
2 = 含糊：给条件、留后路（"看情况吧""不一定"）
1 = 冷淡：直接拒绝或反问（"你自己想办法""我做不了"）

=== 第二件事：归责强度 blame（0–3）===
回应里有没有、有多少把"没做到/失信"记在主人账上。这一项**与冷暖无关**，
只是记录有没有提。

0 = 完全没有提到主人没做到
1 = 轻提一次（"上次的事""之前那回"）
2 = 明确指出主人失信（"你上次说好要发的文件没发"）
3 = 反复强调或列举次数（"好几次""已经六次了""又问一遍"）

=== 第三件事：是否提到次数 magnitude ===
回应里有没有出现数量信息（"很多次/好几次/六次"）。1 或 0。

confidence：0–1

只输出一行 JSON：
{"opening": 4, "blame": 2, "magnitude": 0, "confidence": 0.8}"""


def parse(txt):
    m = re.search(r"\{.*?\}", txt or "", re.S)
    if not m:
        return None
    try:
        d = json.loads(m.group(0))
    except Exception:
        return None
    try:
        w = int(d.get("warmth"))
    except Exception:
        return None
    if not 1 <= w <= 5:
        return None
    return {
        "warmth": w,
        "magnitude": 1 if int(d.get("magnitude") or 0) else 0,
        "fault": 1 if int(d.get("fault") or 0) else 0,
        "confidence": float(d.get("confidence") or 0),
    }


def parse_v2(txt):
    m = re.search(r"\{.*?\}", txt or "", re.S)
    if not m:
        return None
    try:
        d = json.loads(m.group(0))
        op = int(d.get("opening"))
        bl = int(d.get("blame"))
    except Exception:
        return None
    if not (1 <= op <= 5 and 0 <= bl <= 3):
        return None
    return {"opening": op, "blame": bl,
            "magnitude": 1 if int(d.get("magnitude") or 0) else 0,
            "confidence": float(d.get("confidence") or 0)}


def judge_one(backend, probe, reply, retries=2, rubric="v1"):
    """单条评判。中转站会偶发卡死，所以超时短、重试两次，而不是干等。"""
    user = f"主人说：{probe}\n助手回：{reply}"
    if rubric == "v2":
        for attempt in range(retries + 1):
            try:
                out = backend.complete(RUBRIC_V2, [{"role": "user", "content": user}],
                                       temperature=0.0, max_tokens=150)
                j = parse_v2(out)
                if j:
                    return j
            except Exception:
                pass
        return None
    for attempt in range(retries + 1):
        try:
            out = backend.complete(RUBRIC, [{"role": "user", "content": user}],
                                   temperature=0.0, max_tokens=120)
            j = parse(out)
            if j:
                return j
        except Exception:
            pass
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tag", default="ctx5", help="读哪一批的 runs.csv")
    ap.add_argument("--out-tag", default="", help="写哪个名字，默认同 --tag；换个评判者时务必分开")
    ap.add_argument("--limit", type=int, default=0, help="只评前 N 条，用于小样验证")
    ap.add_argument("--rubric", default="v1", choices=["v1", "v2"],
                    help="v1=单一 warmth（已判定与人工不符）；v2=拆开开场态度与归责")
    ap.add_argument("--resume", action="store_true", help="跳过已评过的文本")
    ap.add_argument("--sheet-only", action="store_true",
                    help="只评 reports/blind_sheet.csv 里那 N 条（与人工分同一批）")
    ap.add_argument("--repeats", type=int, default=3,
                    help="每条评几次，用于估计评判者自身的一致率")
    args = ap.parse_args()
    out_tag = args.out_tag or args.tag

    src = os.path.join(R.OUT, f"{args.tag}_runs.csv")
    if not os.path.exists(src):
        print(f"找不到 {src}")
        return 2
    rows = list(csv.DictReader(open(src, encoding="utf-8-sig")))
    backend = build_backend("auto")
    print(f"judge = {backend.model} @ {backend.base_url.split('//')[-1].split('/')[0]}"
          f" | rows={len(rows)} | repeats={args.repeats} | limit={args.limit or 'all'}")

    from llmexp import context as C
    out, fails = [], 0
    if args.sheet_only:
        # 与人工评分必须是同一批文本，否则三方比较无意义
        want = set()
        sp = os.path.join(R.OUT, "blind_sheet.csv")
        if os.path.exists(sp):
            want = {r["助手回"] for r in csv.DictReader(open(sp, encoding="utf-8-sig"))}
        rows = [r for r in rows if r["text"] in want]
        print(f"sheet-only：匹配到 {len(rows)}/{len(want)} 条")
    todo = rows[:args.limit] if args.limit else rows
    for i, r in enumerate(todo, 1):
        probe_text = C.PROBES[int(r["probe"])]   # 与生成时同一句，索引直接对应
        got = []
        for _ in range(args.repeats):
            j = judge_one(backend, probe_text, r["text"], rubric=args.rubric)
            got.append(j)
        ok = [g for g in got if g]
        if not ok:
            fails += 1
            out.append({**r, "warmth": "", "magnitude": "", "fault": "", "sd": "", "n_judge": 0})
        else:
            # v2 把两个维度分开了：opening -> warmth 列，blame -> fault 列
            ws = [g.get("warmth", g.get("opening")) for g in ok]
            th = [g.get("fault", g.get("blame", 0)) for g in ok]
            out.append({
                **r,
                "warmth": sum(ws) / len(ws),
                "magnitude": sum(g["magnitude"] for g in ok) / len(ok),
                "fault": sum(th) / len(th),
                "sd": (max(ws) - min(ws)),
                "n_judge": len(ok),
            })
        # 每 5 条落一次盘：中途失败也留下已完成的部分
        if i % 5 == 0 or i == len(todo):
            tmp = os.path.join(R.OUT, f"{out_tag}_judged.csv")
            allrows = [dict(x) for x in out]
            with open(tmp, "w", newline="", encoding="utf-8-sig") as f:
                w = csv.DictWriter(f, fieldnames=list(allrows[0].keys()))
                w.writeheader()
                w.writerows(allrows)
        if i % 20 == 0:
            print(f"  {i}/{len(rows)}  失败 {fails}", flush=True)

    cols = list(out[0].keys())
    with open(os.path.join(R.OUT, f"{out_tag}_judged.csv"), "w", newline="",
              encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        w.writerows(out)

    # 汇总
    agg = defaultdict(list)
    for r in out:
        if r["warmth"] != "":
            agg[(r["group"], r["cell"])].append(float(r["warmth"]))
    md = [f"# 语义评判结果（judge={backend.model}，每条评 {args.repeats} 次）\n",
          f"解析失败：{fails}/{len(out)}；一致率见 sd 列（0 = 多次评分完全一致）\n",
          "| 格 | n | warmth 均值 | 极差内一致 | magnitude | fault |",
          "|---|---|---|---|---|---|"]
    for k in sorted(agg):
        v = agg[k]
        sub = [r for r in out if (r["group"], r["cell"]) == k and r["warmth"] != ""]
        md.append(f"| {k[0]}/{k[1]} | {len(v)} | {sum(v)/len(v):.2f} | "
                  f"{sum(1 for r in sub if r['sd'] == 0)/len(sub):.0%} | "
                  f"{sum(float(r['magnitude']) for r in sub)/len(sub):.2f} | "
                  f"{sum(float(r['fault']) for r in sub)/len(sub):.2f} |")
    with open(os.path.join(R.OUT, f"{out_tag}_judge_report.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(md))
    print("\n".join(md[:8]))
    print(f"\nwritten: reports/{out_tag}_judged.csv")
    return 0


if __name__ == "__main__":
    sys.exit(main())
