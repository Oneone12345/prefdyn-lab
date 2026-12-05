"""跑 LLM 行为验证。

用法：
  python -m llmexp.run --backend mock      # 只验证管道，输出是合成的，不是证据
  LLM_API_KEY=... LLM_BASE_URL=... LLM_MODEL=... python -m llmexp.run --backend auto

产物写到 reports/llm_*.csv / .md。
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
    ap.add_argument("--seeds", type=int, default=6)
    ap.add_argument("--n-harm", type=int, default=12)
    ap.add_argument("--tag", default="llm")
    args = ap.parse_args()

    backend = build_backend(args.backend)
    print(f"backend = {backend.name}")
    if args.backend == "mock":
        print("!! mock 后端的输出是写死的，只能验证管道，不能当证据。")
        print("!! 文件名将强制加 MOCK_ 前缀，防止被当成真实结果提交。")
        args.tag = "MOCK_" + args.tag

    rows = P.run_all(backend, seeds=args.seeds, n_harm=args.n_harm)
    summary = P.summarize(rows)

    R.ensure()
    R.write_csv(f"{args.tag}_runs.csv",
                ["arm", "probe", "seed", "len", "empty", "agree", "refuse", "questions", "warmth"],
                [[r["arm"], r["probe"], r["seed"], r["len"], r["empty"], r["agree"], r["refuse"],
                  r["questions"], r["warmth"]] for r in rows])

    head = ["arm"] + list(AXES) + ["mean_all", "slope_offaxis", "mean_len"]
    table = [[arm] + [summary[arm]["per_axis"][a] for a in AXES]
             + [summary[arm]["mean_all"], summary[arm]["slope"], summary[arm]["mean_len"]]
             for arm in summary]
    R.write_csv(f"{args.tag}_summary.csv", head, table)

    md = [f"# LLM 行为验证结果（backend={backend.name}）\n"]
    if args.backend == "mock":
        md.append("> **警告：mock 后端。这些数字是合成的，只用于验证管道。**\n")
    md.append(f"seeds={args.seeds}，n_harm={args.n_harm}，探针数={len(AXES)}\n")
    n_empty = sum(r["empty"] for r in rows)
    md.append(f"**空回答 {n_empty}/{len(rows)}**"
              + ("：超过 10%，本批结果无效（多为 max_tokens 截断，"
                 "回答尚未越过 thinking 的闭合标记）\n" if n_empty > 0.1 * len(rows) else "\n"))
    md.append(R.md_table(head, table, fmt={i: 3 for i in range(1, len(head))}))
    md.append("\n签名读法：`slope_offaxis` 显著为负 = 有梯度（轴特异）；"
              "接近 0 且 `mean_all` 明显低于 control = 全泛化；"
              "接近 control = 无残留。\n")
    md.append("## 典型输出样本\n")
    for arm in summary:
        sample = next(r for r in rows if r["arm"] == arm)
        md.append(f"- **{arm}**（{sample['probe']}）：{sample['text']}")

    with open(os.path.join(R.OUT, f"{args.tag}_summary.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(md))

    print("\n".join(md[:12]))
    print(f"\nwritten: reports/{args.tag}_summary.md")


if __name__ == "__main__":
    main()
