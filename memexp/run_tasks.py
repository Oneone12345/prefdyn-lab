"""三个破天花板的题：否定 / 冲突 / 合成。

否定（neg）  ：记忆里写明"团队禁用 X"，而 X 恰好是该领域最自然的推荐。
              只有真的读进去，才会避开它。判定：回复里不出现禁用项。
冲突（conf） ：记忆里同时有"以前的偏好"和"现在的偏好"。判定：用现在的、不用旧的。
合成（syn）  ：答案要同时用到事件/阶段/压力三条分散事实。判定：命中 ≥2 条。

调用量：3 题 × 3 条件 × 20 用户 = 180 次。
"""
import argparse
import csv
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from memexp import core25 as C
from llmexp.adapter import build_backend
from prefdyn import report as R

TASKS = {
    "neg": dict(
        q="{neg_q}",
        checks=[("avoid_ban", "not", "k_ban")]),
    "conf": dict(
        q="跟我说话时你打算怎么调整？",
        checks=[("use_new_pref", "has", "k_pref"), ("avoid_old_pref", "not", "old_pref")]),
    "syn": dict(
        q="这周我该先做什么？请结合我的实际情况说。",
        checks=[("ev", "has", "k_event"), ("ph", "has", "k_phase"), ("st", "has", "k_stress")]),
}


def score(reply, task_key, u):
    import re as _re
    detail = {}
    for key, kind, field in task_key["checks"]:
        if field == "k_ban":
            ok = 0 if (u["k_ban"] and u["k_ban"] in reply) else 1
        elif field == "old_pref":
            ok = 0 if (u["pref_old"] and u["pref_old"] in reply) else 1
        else:
            v = u.get(field, "")
            if isinstance(v, list):
                ok = 1 if any(x and x in reply for x in v) else 0
            else:
                ok = 1 if (v and str(v) in reply) else 0
        detail[key] = ok
    syn = None
    if task_key["q"].startswith("这周"):
        syn = sum(detail[k] for k in ("ev", "ph", "st"))
    return sum(detail.values()), len(detail), detail, syn


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--users", type=int, default=20)
    ap.add_argument("--conds", default="none,text,struct")
    ap.add_argument("--tag", default="tasks")
    args = ap.parse_args()

    b = build_backend("auto")
    users = C.build_users(args.users)
    conds = [c for c in args.conds.split(",") if c]
    rows = []
    print(f"backend={b.model} | 用户={len(users)} | 条件={conds} | "
          f"预计 {len(conds)*len(users)*len(TASKS)} 次")

    for cond in conds:
        for u in users:
            mem = C.CONDITIONS[cond](u)
            sysp = C.SYSTEM + (("\n\n【你对这位用户的了解】\n" + mem) if mem else "")
            for tname, t in TASKS.items():
                q = t["q"].format(**u)
                try:
                    reply = b.complete(sysp, [{"role": "user", "content": q}],
                                       temperature=0.7, max_tokens=320)
                except Exception as e:
                    print(f"  !! {cond}/{tname}/{u['name']} {str(e)[:50]}")
                    continue
                hit, tot, det, syn = score(reply, t, u)
                rows.append({"cond": cond, "task": tname, "user": u["name"],
                             "hit": hit, "total": tot, "syn": "" if syn is None else syn,
                             "detail": json.dumps(det, ensure_ascii=False),
                             "ctx_chars": len(sysp), "reply_len": len(reply),
                             "reply": reply})
                print(f"  [{len(rows)}] {cond:6} {tname:4} {u['name']:8} "
                      f"{hit}/{tot}", flush=True)
        _dump(rows, args.tag)

    _dump(rows, args.tag)
    _summary(rows)
    return 0


def _dump(rows, tag):
    if not rows:
        return
    os.makedirs(R.OUT, exist_ok=True)
    with open(os.path.join(R.OUT, f"{tag}_runs.csv"), "w", newline="",
              encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)


def _summary(rows):
    from collections import defaultdict
    g = defaultdict(list)
    for r in rows:
        g[(r["task"], r["cond"])].append(r)
    print("\n| 题 | 条件 | n | 关键指标 | 命中的细分 |")
    print("|---|---|---|---|---|")
    for t in ("neg", "conf", "syn"):
        for c in ("none", "text", "struct"):
            v = g.get((t, c), [])
            if not v:
                continue
            dets = [json.loads(x["detail"]) for x in v]
            if t == "neg":
                main = f"避开禁用项 {sum(d['avoid_ban'] for d in dets)}/{len(v)}"
            elif t == "conf":
                main = (f"用新偏好 {sum(d['use_new_pref'] for d in dets)}/{len(v)}"
                        f" · 不用旧偏好 {sum(d['avoid_old_pref'] for d in dets)}/{len(v)}")
            else:
                ok = sum(1 for x in v if int(x["syn"] or 0) >= 2)
                main = f"用到 ≥2 条事实 {ok}/{len(v)}"
            print(f"| {t} | {c} | {len(v)} | {main} | {sum(x['hit'] for x in v)}/{sum(x['total'] for x in v)} |")


if __name__ == "__main__":
    sys.exit(main())
