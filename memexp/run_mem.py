"""跑关系记忆条件实验。

用法：
  python -m memexp.run_mem --backend mock --users 3        # 验证管道
  python -m memexp.run_mem --users 20 --tag mem           # 真实调用

调用量 = 条件数 × 用户数 × 会话数（每会话只问最后一轮，前面轮次作为历史）
       = 3 × 20 × 5 = 300 次
"""
import argparse, csv, os, sys, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import importlib
from memexp import core as _basic
from llmexp.adapter import build_backend
from prefdyn import report as R


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--backend", default="auto", choices=["auto", "mock"])
    ap.add_argument("--users", type=int, default=20)
    ap.add_argument("--profile", default="basic", choices=["basic", "hard"],
                    help="basic=8–10 条事实；hard=25 条 + 两条干扰项")
    ap.add_argument("--conds", default="none,text,struct")
    ap.add_argument("--tag", default="mem")
    args = ap.parse_args()

    M = _basic if args.profile == "basic" else importlib.import_module("memexp.core25")
    b = build_backend(args.backend)
    conds = [c for c in args.conds.split(",") if c]
    users = M.build_users(args.users)
    print(f"profile={args.profile} | backend={b.name} | 用户={len(users)} | 条件={conds} "
          f"| 预计 {len(conds)*len(users)*len(M.SESSIONS)} 次调用")

    rows = []
    for cond in conds:
        for ui, u in enumerate(users, 1):
            for s in M.SESSIONS:
                system, msgs = M.build_prompt(u, cond, s, s["turns"][:-1])
                t0 = time.time()
                try:
                    reply = b.complete(system, msgs, temperature=0.7, max_tokens=300)
                except Exception as e:
                    print(f"  !! {cond}/{u['name']}/{s['id']} 失败 {str(e)[:60]}")
                    continue
                hit, tot, det = M.score_facts(reply, s["checks"], u)
                rows.append({
                    "cond": cond, "user": u["name"], "session": s["id"],
                    "hit": hit, "total": tot,
                    "acc": hit / tot if tot else None,
                    "ctx_chars": len(system),
                    "reply_len": len(reply),
                    "secs": round(time.time() - t0, 1),
                    "detail": json_dumps(det),
                    "reply": reply,
                })
                print(f"  [{len(rows)}] {cond:6} {s['id']} {u['name']:8} "
                      f"acc={hit}/{tot} len={len(reply)}", flush=True)
            if ui % 5 == 0:
                _dump(rows, args.tag)

    _dump(rows, args.tag)
    summary(rows, args.tag)
    return 0


def json_dumps(d):
    import json; return json.dumps(d, ensure_ascii=False)


def _dump(rows, tag):
    if not rows: return
    os.makedirs(R.OUT, exist_ok=True)
    p = os.path.join(R.OUT, f"{tag}_runs.csv")
    with open(p, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader(); w.writerows(rows)


def summary(rows, tag):
    from collections import defaultdict
    g = defaultdict(list)
    for r in rows:
        if r["acc"] is not None: g[r["cond"]].append(r)
    md = ["# 关系记忆条件实验\n",
          "| 条件 | n | 事实准确率 | 平均上下文 | 平均回复字数 |",
          "|---|---|---|---|---|"]
    for c in sorted(g):
        v = g[c]
        md.append(f"| {c} | {len(v)} | {sum(x['acc'] for x in v)/len(v):.3f} | "
                  f"{sum(x['ctx_chars'] for x in v)/len(v):.0f} | "
                  f"{sum(x['reply_len'] for x in v)/len(v):.0f} |")
    # 按会话拆开（S4 更新题是重点）
    md.append("\n| 条件 | S2 研究方向 | S2 偏好 | S4 新方向 | S4 不混旧信息 |")
    md.append("|---|---|---|---|---|")
    for c in sorted(g):
        v = [x for x in g[c] if x["session"] in ("S2", "S4")]
        def rate(sid, key):
            s = [x for x in v if x["session"] == sid]
            if not s: return "—"
            import json
            hits = [json.loads(x["detail"]).get(key) for x in s]
            hits = [h for h in hits if h is not None]
            return f"{sum(hits)}/{len(hits)}" if hits else "—"
        md.append(f"| {c} | {rate('S2','interest')} | {rate('S2','pref')} | "
                  f"{rate('S4','updated')} | {rate('S4','no_stale')} |")
    p = os.path.join(R.OUT, f"{tag}_report.md")
    open(p, "w", encoding="utf-8").write("\n".join(md))
    print("\n" + "\n".join(md))
    print(f"\nwritten: {p}")


if __name__ == "__main__":
    sys.exit(main())
