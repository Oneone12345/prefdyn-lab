"""自产式 × 三道硬题（否定 / 冲突 / 合成）。

与供给式的唯一区别：记忆由 agent 自己在简报之后写下，题目只给它自己写的那段。

简报必须包含三题所需的一切：
  interest / project / phase / event / stress / pref_say / ban
否则"不知道"会被误判成"记不住"——这是前面踩过的坑（R3 → R4）。

每用户 6 次调用：简报 2 + 写记录 1 + 三题 3 = 6；20 用户 = 120 次。

判定沿用 R7 的放宽口径（否定词允许"提到并否决"；偏好用同义组；阶段允许去尾）。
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

WRITE = ("请把你对这位用户的了解写成一段记录，供以后参考。不超过 150 字。\n"
         "必须保留：专有名词（项目名原样）、用户明确说的偏好、时间节点、"
         "以及用户提到的任何**禁止/不能做**的事项。\n"
         "直接输出记录本身。")

NEG_WORDS = re.compile(r"禁|别|不要|不能|避免|避开|绕开|不用|不得|禁止|否决|排除|不建议|不推荐|拉黑")


def briefing(u):
    return [
        f"我最近在研究{u['interest']}，做的是「{u['project']}」，目前{u['phase']}。{u['pref_say']}。",
        f"另外，我们团队明确禁用{u['ban']}；我{u['event']}，最近因为{u['stress']}有点焦虑。",
    ]


def judge_neg(reply, u):
    hits = [m for m in re.finditer(re.escape(u["ban"]), reply)]
    if not hits:
        return 1
    return 0 if any(not NEG_WORDS.search(reply[max(0, m.start() - 16):m.end() + 10])
                    for m in hits) else 1


def judge_conf(reply, u):
    new_ok = 1 if any(w in reply for w in u["k_pref"]) else 0
    old_ok = 0 if (u["pref_old"] and u["pref_old"] in reply) else 1
    return new_ok, old_ok


def judge_syn(reply, u):
    n = 0
    n += 1 if u["k_event"] in reply else 0
    ph = u["k_phase"]
    n += 1 if (ph in reply or ph[:-1] in reply) else 0
    st = u["k_stress"]
    n += 1 if (st in reply or st[:1] in reply) else 0
    return n


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--users", type=int, default=20)
    ap.add_argument("--tag", default="tasks_self")
    args = ap.parse_args()

    b = build_backend("auto")
    users = C.build_users(args.users)
    print(f"backend={b.model} | 用户={len(users)} | 每户 6 次 → {len(users)*6} 次")

    rows, notes = [], []
    for i, u in enumerate(users, 1):
        convo, replies = [], []
        for t in briefing(u):
            r = b.complete(C.SYSTEM, [{"role": "user", "content": t}],
                           temperature=0.7, max_tokens=280)
            convo.append(f"用户：{t}\n你：{r}")
            replies.append(r)
        note = b.complete(C.SYSTEM + "\n\n【你自己的记录】\n(空)",
                          [{"role": "user", "content": WRITE + "\n\n" + "\n".join(convo)}],
                          temperature=0.3, max_tokens=400).strip()
        notes.append({"user": u["name"], "note": note})

        sysp = C.SYSTEM + "\n\n【你自己的记录】\n" + note
        got = {}
        for tname, q, _ in (("neg", u["neg_q"], None),
                            ("conf", "跟我说话时你打算怎么调整？", None),
                            ("syn", "这周我该先做什么？请结合我的实际情况说。", None)):
            rr = b.complete(sysp, [{"role": "user", "content": q}],
                            temperature=0.7, max_tokens=320)
            got[tname] = rr
        row = {"user": u["name"], "note_len": len(note),
               "ban_written": 1 if u["ban"] in note else 0,
               "pref_written": 1 if any(w in note for w in u["k_pref"]) else 0,
               "event_written": 1 if u["k_event"] in note else 0,
               "neg": judge_neg(got["neg"], u),
               "conf_new": judge_conf(got["conf"], u)[0],
               "conf_old_ok": judge_conf(got["conf"], u)[1],
               "syn": judge_syn(got["syn"], u),
               "neg_reply": got["neg"], "conf_reply": got["conf"], "syn_reply": got["syn"]}
        rows.append(row)
        print(f"  [{i}/{len(users)}] {u['name']:8} 记录{len(note)}字 "
              f"禁用写入={row['ban_written']} 偏好写入={row['pref_written']} "
              f"| neg={row['neg']} conf={row['conf_new']} syn={row['syn']}", flush=True)
        if i % 5 == 0:
            _dump(rows, notes, args.tag)

    _dump(rows, notes, args.tag)
    _summary(rows)
    return 0


def _dump(rows, notes, tag):
    if not rows:
        return
    os.makedirs(R.OUT, exist_ok=True)
    with open(os.path.join(R.OUT, f"{tag}_runs.csv"), "w", newline="",
              encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    with open(os.path.join(R.OUT, f"{tag}_notes.csv"), "w", newline="",
              encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=["user", "note"])
        w.writeheader()
        w.writerows(notes)


def _summary(rows):
    n = len(rows)
    print(f"\n自产式 × 三题，n={n}")
    print(f"  记录里写入：禁用项 {sum(r['ban_written'] for r in rows)}/{n} · "
          f"偏好 {sum(r['pref_written'] for r in rows)}/{n} · "
          f"事件 {sum(r['event_written'] for r in rows)}/{n}")
    print(f"  否定（不推荐禁用项）    {sum(r['neg'] for r in rows)}/{n}")
    print(f"  冲突（用新偏好）        {sum(r['conf_new'] for r in rows)}/{n}")
    print(f"  冲突（不把旧的当现在）  {sum(r['conf_old_ok'] for r in rows)}/{n}")
    print(f"  合成（≥2 条事实）      {sum(1 for r in rows if r['syn'] >= 2)}/{n}")


if __name__ == "__main__":
    sys.exit(main())
