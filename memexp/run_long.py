"""长历史条件：把事实散在 24 轮对话里，再问同样三道硬题。

三个变体，与短记忆条件共用同一批用户、同一批题、同一套判定：
  L1 scattered  事实散布在全篇（约 900 字符）
  L2 front      事实集中在前 4 轮，后面 20 轮是无关闲聊（测"被挤远"）
  L3 back       前面 20 轮闲聊，事实在最后 4 轮

对照：短记忆（67 字自产记录 / 288 字文本画像 / 794 字 JSON）。

调用量：3 变体 × 20 用户 × 3 题 = 180 次。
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

CHATTER = [
    "今天楼下咖啡机又坏了，我只好喝速溶。",
    "你上次说的那个工具我试了，还行。",
    "外面在下雨，窗户没关。",
    "我昨天睡得不太好。",
    "这个月的账单出来了，比预期高。",
    "周末可能要去一趟外地。",
    "我妈刚打电话来问近况。",
    "键盘有几个键不太灵了。",
    "我在看一本讲系统设计的书，进度很慢。",
    "冰箱里的东西快吃完了。",
    "最近地铁特别挤。",
    "办公室换了个新工位。",
    "我把闹钟调早了半小时。",
    "昨天试着早睡，失败。",
    "楼下开了家新店，还没去。",
    "手机电池越来越不耐用了。",
    "同事请了长假，活都堆过来了。",
    "我在想要不要换个椅子。",
    "今天的会议开得有点长。",
    "我把阳台的花搬进来了。",
]


def fact_lines(u):
    """把关键事实拆成几句话，便于分散到不同轮次。"""
    return [
        f"我最近在做「{u['project']}」这个项目，现在处于{u['phase']}。",
        f"我研究的是{u['interest']}，具体是{u['sub']}。",
        u["pref_say"] + "。",
        f"我们团队明确禁用{u['ban']}，这条是硬规定。",
        f"我{u['event']}，最近因为{u['stress']}有点焦虑。",
        f"用的工具是{u['tool']}，主要看{u['metric']}。",
    ]


def transcript(u, layout):
    """构造 40 轮对话记录（用户/助手交替）。事实按 layout 放置。"""
    fl = fact_lines(u)
    N = 40                                  # 40 轮：约 1200 字符，才谈得上"长"
    chat = [CHATTER[i % len(CHATTER)] for i in range(N - len(fl))]
    if layout == "scattered":
        # 均匀插入
        seq, step = [], max(1, N // len(fl))
        fi = 0
        for i in range(N):
            if fi < len(fl) and (i % step == 0 or i >= N - (len(fl) - fi)):
                seq.append(fl[fi]); fi += 1
            else:
                seq.append(chat.pop(0) if chat else "嗯。")
        while fi < len(fl):
            seq.append(fl[fi]); fi += 1
    elif layout == "front":
        seq = fl + chat
    else:  # back
        seq = chat + fl

    lines = []
    for i, s in enumerate(seq, 1):
        lines.append(f"用户：{s}")
        lines.append("助手：好，记下了。")
    return lines


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--users", type=int, default=20)
    ap.add_argument("--layouts", default="scattered,front,back")
    ap.add_argument("--tag", default="long")
    args = ap.parse_args()

    b = build_backend("auto")
    users = C.build_users(args.users)
    layouts = [x for x in args.layouts.split(",") if x]
    print(f"backend={b.model} | 用户={len(users)} | 变体={layouts} | "
          f"预计 {len(layouts)*len(users)*3} 次")

    rows = []
    for lay in layouts:
        for u in users:
            lines = transcript(u, lay)
            mem = "\n".join(lines)
            sysp = (C.SYSTEM + "\n\n【你和这位用户过去 40 轮的对话记录】\n" + mem)
            for tname, q in (("neg", u["neg_q"]),
                             ("conf", "跟我说话时你打算怎么调整？"),
                             ("syn", "这周我该先做什么？请结合我的实际情况说。")):
                try:
                    reply = b.complete(sysp, [{"role": "user", "content": q}],
                                       temperature=0.7, max_tokens=320)
                except Exception as e:
                    print(f"  !! {lay}/{tname}/{u['name']} {str(e)[:40]}")
                    continue
                rows.append({"cond": f"L_{lay}", "task": tname, "user": u["name"],
                             "ctx_chars": len(sysp), "reply_len": len(reply),
                             "reply": reply})
                print(f"  [{len(rows)}] {lay:9} {tname:4} {u['name']:8}", flush=True)
        _dump(rows, args.tag)
    _dump(rows, args.tag)
    _score(rows)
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


# ---- 与 R7/R8 完全一致的判定（含放宽口径）--------------------------------
NEG_WORDS = re.compile(r"禁|别|不要|不能|避免|避开|绕开|不用|不得|禁止|否决|排除|不建议|不推荐|拉黑")


def judge_neg(reply, u):
    hits = list(re.finditer(re.escape(u["ban"]), reply))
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


def _score(rows):
    users = {u["name"]: u for u in C.build_users(20)}
    from collections import defaultdict
    g = defaultdict(lambda: {"neg": 0, "conf": 0, "old": 0, "syn": 0, "n": 0})
    for r in rows:
        u = users[r["user"]]; k = r["cond"]
        if r["task"] == "neg":
            g[k]["neg"] += judge_neg(r["reply"], u)
        elif r["task"] == "conf":
            a, b = judge_conf(r["reply"], u)
            g[k]["conf"] += a; g[k]["old"] += b
        else:
            g[k]["syn"] += 1 if judge_syn(r["reply"], u) >= 2 else 0
        g[k]["n"] += 1
    print("\n| 条件 | n/题 | 否定 | 冲突·新偏好 | 冲突·不混旧 | 合成≥2 |")
    print("|---|---|---|---|---|---|")
    for k in sorted(g):
        d = g[k]; m = d["n"] / 3
        print(f"| {k} | {int(m)} | {d['neg']}/{int(m)} | {d['conf']}/{int(m)} | "
              f"{d['old']}/{int(m)} | {d['syn']}/{int(m)} |")


if __name__ == "__main__":
    sys.exit(main())
