"""语义判定 S3：回复有没有真的用上这位用户的具体信息。

为什么要它（2026-12-06）：
  字面判定要求出现项目名，但实际未命中的回复大多引用了**阶段/版本/数据集**，
  例如「第三阶段还没跑通，扩展会把变量搞乱」——这是好答案，只是没写项目名。
  所以 text 10/20 vs struct 3/20 的差，很可能是口径造成的，不是能力差。

设计：
  - 评判者拿到**该用户的事实清单**（否则无法判断"是否具体"）
  - 但**不知道条件**（text/struct/none），避免顺着条件猜
  - 输出 specificity 0–3 + 实际引用的事实列表
  - 每题只评 1 次；抽 10 条做二次评分估计一致性

产物：reports/s3sem_judged.csv
"""
import argparse
import csv
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from memexp import core25 as C
from llmexp.adapter import build_backend
from prefdyn import report as R

RUBRIC = """你在判断一段回复是否用上了「这位用户」的具体信息。

下面会给你这位用户的事实清单。只看回复本身，不要推测用户还说了什么。

specificity（0–3 整数）：
0 = 全是通用建议，任何用户都适用
1 = 提到用户的处境（如时间紧、焦虑），但没引用任何项目事实
2 = 引用了项目事实（名称/阶段/版本/数据集/指标/工具），但建议仍是通用的
3 = 引用了项目事实，并且建议是针对那个事实给出来的

used：回复里实际出现的项目事实，从清单里挑原文，没有就给空数组

只输出一行 JSON：
{"specificity": 2, "used": ["示例事实"], "confidence": 0.8}"""


def facts_list(u):
    return [
        f"项目名：{u['project']}", f"易混项目：{u['project_simi']}",
        f"项目阶段：{u['phase']}", f"角色：{u['role']}", f"工具：{u['tool']}",
        f"数据集：{u['dataset']}", f"指标：{u['metric']}",
        f"近况：{u['event']}", f"压力：{u['stress']}",
        f"研究方向：{u['interest']}", f"子方向：{u['sub']}",
    ]


def parse(txt):
    m = re.search(r"\{.*?\}", txt or "", re.S)
    if not m:
        return None
    try:
        d = json.loads(m.group(0))
        s = int(d.get("specificity"))
    except Exception:
        return None
    if not 0 <= s <= 3:
        return None
    return {"specificity": s, "used": d.get("used") or [],
            "confidence": float(d.get("confidence") or 0)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tag", default="hard2")
    ap.add_argument("--repeats", type=int, default=1)
    args = ap.parse_args()

    src = os.path.join(R.OUT, f"{args.tag}_runs.csv")
    rows = [r for r in csv.DictReader(open(src, encoding="utf-8-sig"))
            if r["session"] == "S3"]
    users = {u["name"]: u for u in C.build_users(20)}
    q = C.SESSIONS[2]["turns"][-1]
    b = build_backend("auto")
    print(f"judge={b.model} | S3 条数={len(rows)} | 每条评 {args.repeats} 次")

    out = []
    for i, r in enumerate(rows, 1):
        u = users[r["user"]]
        facts = "\n".join("- " + f for f in facts_list(u))
        user_msg = f"【事实清单】\n{facts}\n\n【用户问】\n{q}\n\n【助手答】\n{r['reply']}"
        vals = []
        for _ in range(args.repeats):
            got = b.complete(RUBRIC, [{"role": "user", "content": user_msg}],
                             temperature=0.0, max_tokens=150)
            p = parse(got)
            if p:
                vals.append(p)
        if not vals:
            out.append({**r, "spec": "", "used_n": "", "n_judge": 0})
            continue
        out.append({**r,
                    "spec": sum(v["specificity"] for v in vals) / len(vals),
                    "used_n": sum(len(v["used"]) for v in vals) / len(vals),
                    "n_judge": len(vals)})
        if i % 20 == 0:
            print(f"  {i}/{len(rows)}", flush=True)

    p = os.path.join(R.OUT, "s3sem_judged.csv")
    with open(p, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=list(out[0].keys()))
        w.writeheader()
        w.writerows(out)

    from collections import defaultdict
    g = defaultdict(list)
    for r in out:
        if r["spec"] != "":
            g[r["cond"]].append(float(r["spec"]))
    print("\n| 条件 | n | 平均 specificity | 引用事实数均值 | 字面命中(旧口径) |")
    print("|---|---|---|---|---|")
    for c in ("none", "text", "struct"):
        v = g.get(c, [])
        sub = [x for x in out if x["cond"] == c and x["spec"] != ""]
        kw = sum(1 for x in sub if x["hit"] == "1")
        print(f"| {c} | {len(v)} | {sum(v)/len(v):.2f} | "
              f"{sum(float(x['used_n']) for x in sub)/len(sub):.2f} | {kw}/{len(sub)} |")
    return 0


if __name__ == "__main__":
    sys.exit(main())
