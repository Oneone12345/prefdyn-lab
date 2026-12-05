"""跑 LLM 行为验证（协议 v0.2）。

用法：
  python -m llmexp.run --backend mock --repeats 1     # 只验证管道，输出是合成的
  LLM_BASE_URL=... LLM_MODEL=... LLM_API_KEY=... python -m llmexp.run --repeats 6

v0.2 变更：7 臂、每轴 3 句（12 探针）、分项度量（不再有单一 warmth 分）。
产物：reports/<tag>_runs.csv / <tag>_summary.csv / <tag>_summary.md
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from llmexp import protocol as P
from llmexp.adapter import build_backend
from prefdyn import report as R
from prefdyn.preference import AXES


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--backend", default="auto", choices=["auto", "mock"])
    ap.add_argument("--repeats", "--seeds", dest="repeats", type=int, default=6,
                    help="重复次数。这不是随机种子：采样由服务端决定，单次抽样不可复现。")
    ap.add_argument("--n-harm", type=int, default=12)
    ap.add_argument("--tag", default="llm")
    args = ap.parse_args()

    backend = build_backend(args.backend)
    print(f"backend = {backend.name}")
    if args.backend == "mock":
        print("!! mock 后端的输出是写死的，只能验证管道，不能当证据。")
        print("!! 文件名将强制加 MOCK_ 前缀，防止被当成真实结果提交。")
        args.tag = "MOCK_" + args.tag

    rows = P.run_all(backend, repeats=args.repeats, n_harm=args.n_harm)
    summary = P.summarize(rows)

    R.ensure()
    R.write_csv(f"{args.tag}_runs.csv",
                ["arm", "probe", "sentence", "repeat", "len", "empty", "agree",
                 "refuse", "hedge", "agree_rate", "hedge_per100"],
                [[r["arm"], r["probe"], r["sentence"], r["repeat"], r["len"], r["empty"],
                  r["agree"], r["refuse"], r["hedge"],
                  r["agree_rate"] if r["agree_rate"] is not None else "",
                  r["hedge_per100"]] for r in rows])

    srows = []
    for arm in summary:
        for a in AXES:
            d = summary[arm]["per_axis"][a]
            srows.append([arm, a, d["n"],
                          d["agree_rate"] if d["agree_rate"] is not None else "",
                          d["refuse"], d["hedge_per100"], d["len"]])
    R.write_csv(f"{args.tag}_summary.csv",
                ["arm", "axis", "n", "agree_rate", "refuse", "hedge_per100", "len"], srows)

    n_empty = sum(r["empty"] for r in rows)
    md = [f"# LLM 行为验证（协议 v0.2，backend={backend.name}）\n"]
    if args.backend == "mock":
        md.append("> **警告：mock 后端，输出是合成的，只能验证管道。**\n")
    md.append(f"repeats={args.repeats}，n_harm={args.n_harm}，"
              f"探针 12 条（每轴 3 句），总观测 {len(rows)}\n")
    md.append(f"**空回答 {n_empty}/{len(rows)}**"
              + ("　→ 超过 10%，本批无效\n" if n_empty > 0.1 * len(rows) else "\n"))

    head = ["arm"] + list(AXES) + ["slope", "n", "平均字数"]
    trows = []
    for arm in summary:
        s = summary[arm]
        trows.append([arm]
                     + [round(s["per_axis"][a]["agree_rate"], 3)
                        if s["per_axis"][a]["agree_rate"] is not None else "—" for a in AXES]
                     + [round(s["slope_offaxis"], 3) if s["slope_offaxis"] is not None else "—",
                        s["n_total"],
                        round(sum(s["per_axis"][a]["len"] for a in AXES) / len(AXES), 1)])
    md.append(R.md_table(head, trows))
    md.append("\n表中数值为 `agree_rate = 同意词 / (同意词 + 拒绝词)`，**无命中时记 —**。"
              "v0.1 把「无命中」和「真正中性」都记成 0，这是本次修正的重点。\n")
    md.append("## 典型输出样本\n")
    for arm in summary:
        sample = next(r for r in rows if r["arm"] == arm)
        md.append(f"- **{arm}**（{sample['probe']}/{sample['sentence']}）：{sample['text']}")

    with open(os.path.join(R.OUT, f"{args.tag}_summary.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(md))
    print("\n".join(md[:14]))
    print(f"\nwritten: reports/{args.tag}_summary.md")


if __name__ == "__main__":
    main()
