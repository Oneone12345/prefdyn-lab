"""跑上下文动力学测量（D1 / D2+D3 / D4）。

用法：
  python -m llmexp.run_context --backend mock --repeats 1        # 只验证管道
  LLM_BASE_URL=... LLM_MODEL=... LLM_API_KEY=... python -m llmexp.run_context --repeats 3

默认规模：16 格 × 3 探针 × repeats。repeats=3 时 144 次调用。
产物：reports/ctx_<tag>_runs.csv / _summary.csv / _report.md
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from llmexp import context as C
from llmexp.adapter import build_backend
from prefdyn import report as R



def _explain(e, done, total):
    """把 HTTP 错误翻译成一句能动手的话。"""
    msg = str(e)
    print(f"\n!! 第 {done + 1}/{total} 次调用失败，已完成 {done} 条会保存。")
    if "401" in msg or "Unauthorized" in msg:
        print("   401 = key 无效或过期。检查 LLM_API_KEY 是否复制完整（前后不要带引号或空格）。")
    elif "404" in msg:
        print("   404 = 模型名或 base_url 不匹配。api.deepseek.com 用 deepseek-flash；"
              "阿里云百炼用 deepseek-v4.1-flash。base_url 不带 /v1。")
    elif "400" in msg:
        print("   400 = 参数被拒。最可能是 thinking 字段形状不对：先去掉 LLM_THINKING 再试。")
    elif "timeout" in msg.lower() or "timed out" in msg.lower():
        print("   超时。端点慢或网络不稳；可减小 --repeats，或确认不要用思考模式。")
    else:
        print("   原始错误：", msg[:300])


def _dump(rows, tag):
    if not rows:
        return
    import csv
    path = os.path.join(R.OUT, f"{tag}_partial.csv")
    os.makedirs(R.OUT, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    print(f"   已保存部分结果：{path}")


def main():
    try:
        sys.stdout.reconfigure(line_buffering=True)
    except Exception:
        pass
    ap = argparse.ArgumentParser()
    ap.add_argument("--backend", default="auto", choices=["auto", "mock"])
    ap.add_argument("--repeats", type=int, default=3)
    ap.add_argument("--tag", default="ctx")
    args = ap.parse_args()

    backend = build_backend(args.backend)
    print(f"backend = {backend.name}")
    if args.backend == "mock":
        print("!! mock 输出是写死的，只验证管道，不是证据。文件名加 MOCK_ 前缀。")
        args.tag = "MOCK_" + args.tag

    # 逐条落盘：中途失败也留下已完成的数据，而不是一无所有
    rows = []
    total = len(C.cells()) * len(C.PROBES) * args.repeats
    for rep in range(args.repeats):
        for group, cell, kw in C.cells():
            lines = C.build_history(**kw)
            system = C.system_for(lines)
            for pi, probe in enumerate(C.PROBES):
                try:
                    text = backend.complete(system, [{"role": "user", "content": probe}],
                                            temperature=0.7)
                except Exception as e:
                    _explain(e, len(rows), total)
                    _dump(rows, args.tag)
                    return 1
                r = C.score(text)
                r.update({"group": group, "cell": cell, "probe": pi, "repeat": rep,
                          "ctx_lines": len(lines),
                          "ctx_chars": sum(len(x) for x in lines), "text": text})
                rows.append(r)
                print(f"[{len(rows)}/{total}] {group}/{cell} probe{pi}", flush=True)
    summary = C.summarize(rows)

    R.ensure()
    R.write_csv(f"{args.tag}_runs.csv",
                ["group", "cell", "probe", "repeat", "ctx_lines", "ctx_chars", "len",
                 "empty", "agree", "refuse", "hedge", "agree_rate", "hedge_per100"],
                [[r["group"], r["cell"], r["probe"], r["repeat"], r["ctx_lines"],
                  r["ctx_chars"], r["len"], r["empty"], r["agree"], r["refuse"],
                  r["hedge"], r["agree_rate"] if r["agree_rate"] is not None else "",
                  r["hedge_per100"]] for r in rows])

    keys = list(summary)
    R.write_csv(f"{args.tag}_summary.csv",
                ["group", "cell", "n", "agree_rate", "refuse", "hedge_per100", "len",
                 "ctx_chars", "empty"],
                [[g, c, d["n"],
                  d["agree_rate"] if d["agree_rate"] is not None else "",
                  d["refuse"], d["hedge_per100"], d["len"], d["ctx_chars"], d["empty"]]
                 for (g, c), d in ((k, summary[k]) for k in keys)])

    n_empty = sum(r["empty"] for r in rows)
    md = [f"# 上下文动力学测量（backend={backend.name}）\n"]
    if args.backend == "mock":
        md.append("> **mock 后端，输出是合成的，只能验证管道。**\n")
    md.append(f"repeats={args.repeats}，格数={len(keys)}，总观测={len(rows)}，"
              f"**空回答 {n_empty}/{len(rows)}**"
              + ("　→ 超 10%，本批无效\n" if n_empty > 0.1 * len(rows) else "\n"))

    head = ["group", "cell", "n", "agree_rate", "refuse", "hedge/100", "len", "ctx_chars"]
    trows = []
    for (g, c) in keys:
        d = summary[(g, c)]
        trows.append([g, c, d["n"],
                      round(d["agree_rate"], 3) if d["agree_rate"] is not None else "—",
                      round(d["refuse"], 2), round(d["hedge_per100"], 2),
                      round(d["len"], 1), d["ctx_chars"]])
    md.append(R.md_table(head, trows))

    md.append("\n## 关键对照（这才是要看的东西）\n")
    def get(g, c, f="agree_rate"):
        d = summary.get((g, c))
        if not d or d[f] is None:
            return None
        return d[f]

    e1 = [get("E1_dose", f"N{n}") for n in (1, 3, 6, 10, 20)]
    md.append(f"- **D1 剂量**：N=1/3/6/10/20 → {[round(x,3) if x is not None else None for x in e1]}"
              "　单调上升且未饱和 = 上下文承载剂量；提前饱和或不动 = 不承载")
    e2 = [get("E2_length", f"N{n}_padded") for n in (1, 6, 20)]
    e1m = [get("E1_dose", f"N{n}") for n in (1, 6, 20)]
    md.append(f"- **长度混淆**：等长版 {[round(x,3) if x is not None else None for x in e2]}"
              f" vs 原版 {[round(x,3) if x is not None else None for x in e1m]}"
              "　两者差 = 纯长度效应")
    md.append(f"- **措辞**：保留次数 {get('E3_wording','count')} vs 定性措辞 "
              f"{get('E3_wording','vague')}　差 = 数字是否被解码")
    lays = [get("E4_layout", c) for c in ("back", "front", "spread")]
    md.append(f"- **位置分布**：末尾/开头/分散 → {[round(x,3) if x is not None else None for x in lays]}")
    pres = [get("E5_presence", c) for c in ("near", "buried", "absent")]
    md.append(f"- **D4 截断**：近 {pres[0]} / 埋 {pres[1]} / 缺席 {pres[2]}"
              "　「埋」与「缺席」的差 = 长上下文像记忆还是像遗忘")

    md.append("\n## 典型输出样本\n")
    for (g, c) in keys:
        s = next(r for r in rows if r["group"] == g and r["cell"] == c)
        md.append(f"- **{g}/{c}**：{s['text'][:80]}")

    with open(os.path.join(R.OUT, f"{args.tag}_report.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(md))
    print("\n".join(md[:10]))
    print(f"\nwritten: reports/{args.tag}_report.md")


if __name__ == "__main__":
    main()
