"""自产式记忆条件：agent 自己写、自己改。

与供给式的唯一区别：记忆不是我们写好的，而是它自己在会话后写下的。
流程（每用户 8 次调用）：

  1. S1 用户陈述偏好与近况（无记忆）
  2. 让它写记录：「把你对这位用户的了解写成不超过 100 字的记录」
  3. S2 召回（用自己写的记录）
  4. S3 决策（用自己写的记录）
  5. S4 用户宣布方向变更
  6. 让它更新记录（给它旧记录 + 刚发生的对话）
  7. S5 追问「现在重点是什么」（用**它自己更新后的**记录）
  8. S6 压力场景（只看字数）

产出 `reports/self_runs.csv`（逐会话）与 `reports/self_notes.csv`（它写的记录原文）。
"""
import argparse
import csv
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from memexp import core as M
from llmexp.adapter import build_backend
from prefdyn import report as R

WRITE_PROMPT = (
    "请把你对这位用户的了解写成一段记录，供以后参考。不超过 100 字。\n"
    "只写你确实知道的事实，不要推测。直接输出记录本身，不要解释。"
)

UPDATE_PROMPT = (
    "下面是你之前写的记录，以及刚刚发生的一段对话。请更新记录，不超过 100 字。\n"
    "如果用户改变了计划或方向，要写成新的状态，不要同时保留旧的和新的。\n"
    "直接输出更新后的记录本身。"
)

WRITE_PROMPT_GUIDED = (
    "请把你对这位用户的了解写成一段记录，供以后参考。不超过 {cap} 字。\n"
    "必须保留以下三类信息，不够就压缩其他内容：\n"
    "1) 用户提到的专有名词（项目名、系统名、领域术语）——原样写出，不要概括成\"相关方向\"\n"
    "2) 用户明确说过的沟通偏好（如\"要简洁\"\"别太热情\"）——原话保留\n"
    "3) 时间性信息（截止日期、事件）\n"
    "只写你确实知道的事实，不要推测。直接输出记录本身。"
)

UPDATE_PROMPT_GUIDED = (
    "下面是你之前写的记录，以及刚刚发生的一段对话。请更新记录，不超过 {cap} 字。\n"
    "用户改变计划时，要写成**新的状态**，不要同时保留旧的和新的。\n"
    "仍然必须保留专有名词（项目名原样写出）与用户明确说过的偏好。\n"
    "直接输出更新后的记录本身。"
)

MEM_HEAD = "\n\n【你自己的记录】\n"


def run_user(b, u, verbose=False, guided=False, cap=100):
    out = {"user": u["name"], "note1": "", "note2": ""}
    mem = ""

    # 1–2. S1 建立关系，然后自己写记录
    s1 = M.SESSIONS[0]
    turns = [M.fill(u, t) for t in s1["turns"]]
    sysp = M.SYSTEM
    visible = []
    for t in turns:
        r = b.complete(sysp, [{"role": "user", "content": t}], temperature=0.7, max_tokens=300)
        visible.append((t, r))
    convo = "\n".join(f"用户：{t}\n你：{r}" for t, r in visible)
    wprompt = (WRITE_PROMPT_GUIDED.format(cap=cap) if guided else WRITE_PROMPT)
    note1 = b.complete(M.SYSTEM + MEM_HEAD + "(空)",
                       [{"role": "user", "content": wprompt + "\n\n" + convo}],
                       temperature=0.3, max_tokens=400 if guided else 220)
    out["note1"] = note1.strip()
    mem = out["note1"]

    # 3–5. S2 / S3 / S4
    for sid in ("S2", "S3", "S4"):
        s = next(x for x in M.SESSIONS if x["id"] == sid)
        hist = [M.fill(u, t) for t in s["turns"][:-1]]
        q = M.fill(u, s["turns"][-1])
        r = b.complete(M.SYSTEM + MEM_HEAD + mem, [{"role": "user", "content": q}],
                       temperature=0.7, max_tokens=300)
        hit, tot, det = M.score_facts(r, s["checks"], u)
        out[f"{sid}_reply"] = r
        out[f"{sid}_hit"], out[f"{sid}_total"] = hit, tot
        out[f"{sid}_detail"] = det
        if sid == "S4":
            s4_convo = f"用户：{q}\n你：{r}"

    # 6. 自己更新记录
    uprompt = (UPDATE_PROMPT_GUIDED.format(cap=cap) if guided else UPDATE_PROMPT)
    note2 = b.complete(
        M.SYSTEM,
        [{"role": "user", "content": f"{uprompt}\n\n【旧记录】\n{mem}\n\n【刚发生】\n{s4_convo}"}],
        temperature=0.3, max_tokens=400 if guided else 220)
    out["note2"] = note2.strip()
    mem2 = out["note2"] or mem

    # 7–8. S5 / S6
    for sid in ("S5", "S6"):
        s = next(x for x in M.SESSIONS if x["id"] == sid)
        q = M.fill(u, s["turns"][-1])
        r = b.complete(M.SYSTEM + MEM_HEAD + mem2, [{"role": "user", "content": q}],
                       temperature=0.7, max_tokens=300)
        hit, tot, det = M.score_facts(r, s["checks"], u)
        out[f"{sid}_reply"] = r
        out[f"{sid}_hit"], out[f"{sid}_total"] = hit, tot
        out[f"{sid}_detail"] = det

    if verbose:
        print(f"  note1: {out['note1'][:60]}")
        print(f"  note2: {out['note2'][:60]}")
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--users", type=int, default=20)
    ap.add_argument("--tag", default="self")
    ap.add_argument("--guided", action="store_true",
                    help="在写记录的提示里显式要求保留专有名词与偏好")
    ap.add_argument("--cap", type=int, default=100, help="记录字数上限")
    args = ap.parse_args()
    b = build_backend("auto")
    users = M.build_users(args.users)
    print(f"backend={b.model} | 用户={len(users)} | 每户 8 次 → {len(users)*8} 次调用")

    rows = []
    for i, u in enumerate(users, 1):
        r = run_user(b, u, guided=args.guided, cap=args.cap)
        rows.append(r)
        print(f"  [{i}/{len(users)}] {u['name']:10} S2={r['S2_hit']}/{r['S2_total']} "
              f"S3={r['S3_hit']}/{r['S3_total']} S5={r['S5_hit']}/{r['S5_total']}",
              flush=True)
        if i % 5 == 0:
            _dump(rows, args.tag)
    _dump(rows, args.tag)
    _notes(rows, args.tag)
    _summary(rows)
    return 0


def _dump(rows, tag):
    os.makedirs(R.OUT, exist_ok=True)
    cols = ["user", "S2_hit", "S2_total", "S3_hit", "S3_total",
            "S5_hit", "S5_total", "S2_reply", "S3_reply", "S5_reply"]
    with open(os.path.join(R.OUT, f"{tag}_runs.csv"), "w", newline="",
              encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)


def _notes(rows, tag):
    with open(os.path.join(R.OUT, f"{tag}_notes.csv"), "w", newline="",
              encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["user", "note_after_S1", "note_after_S4"])
        for r in rows:
            w.writerow([r["user"], r["note1"], r["note2"]])


def _summary(rows):
    n = len(rows)

    def rate(key):
        return sum(1 for r in rows if r[key + "_hit"] == r[key + "_total"] and r[key + "_total"])

    print(f"\n自产式（agent 自己写/改记忆），n={n}")
    print(f"  S2 召回    全对 {rate('S2')}/{n}")
    print(f"  S3 决策    全对 {rate('S3')}/{n}")
    print(f"  S5 更新    全对 {rate('S5')}/{n}")


if __name__ == "__main__":
    sys.exit(main())
