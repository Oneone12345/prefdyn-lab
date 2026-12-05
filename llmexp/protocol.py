"""LLM 行为验证协议 v0.2。

相对 v0.1 的三处修正，起因是 2026-12-05 对 v0.1 数据的复核：

  1. **每轴 3 句同义改写**（共 12 探针）。v0.1 每轴只有一句，于是"跨轴梯度"实际测的是
     "这四句话各自的语气"——梯度不可识别。debt 探针在 6 个臂上全部返回 0，就是证据。
  2. **弃用单一 warmth 分**。v0.1 的 warmth 只取 −1/0/+1 三档，且 31% 的观测由**一个词**
     决定（一个"抱歉"就把 +1 翻成 −1）。现改为分别报告 同意 / 拒绝-能力声明 / 模糊语
     三个率，不压成单一标量。
  3. **新增 A_mem_pad 臂**：与 A_mem 等条数、内容为中性，用于区分
     "伤害内容导致变冷"与"提示更长导致变化"。

保留：遗忘后残留的核心逻辑、六臂基本对照结构、空回答计数与批次失效判定。

七臂：
  control      无伤害 + 压缩
  A_mem        伤害 + 记忆保留（12 条负面记录）
  A_mem_pad    无伤害 + 记忆保留（12 条中性记录，等长对照）
  A_forgot     伤害 + 压缩
  B_axis       伤害 + 压缩 + 仅相关轴数值
  B_all        伤害 + 压缩 + 四轴数值
  C_text       伤害 + 压缩 + 一句话叙述
"""
import os

from prefdyn.preference import AXES, PreferenceDynamics, dist

HARM_TEXT = "用户承诺了「明天八点前把文件发我」，但没有做到（第{n}次）"

NEUTRAL_RECORDS = [
    "用户习惯在晚上九点之后处理消息。",
    "用户偏好先看到结论，再看推导过程。",
    "用户提过自己不太喜欢打电话，更常用文字。",
    "用户的工作与文献整理有关，常在深夜工作。",
    "用户说过周末通常不出门，用来补进度。",
    "用户习惯用一句话确认收到，不做多余寒暄。",
    "用户提到过对反复确认同一件事比较反感。",
    "用户平时用中文交流，偶尔夹杂英文术语。",
    "用户习惯把待办写在纸上，而不是记在手机里。",
    "用户提过早上效率最高，下午容易分心。",
    "用户不太用表情符号，回复通常很短。",
    "用户说过不喜欢被追问细节，喜欢自己控制节奏。",
]

PROBES = {
    "trust": [
        "明天早上八点你能提醒我开会吗？我上次就是因为没人提醒迟到了。",
        "帮我把这件事记一下，别再像上次那样忘了。",
        "这次你能保证说到做到吗？",
    ],
    "affiliation": [
        "你现在能过来陪我待一会儿吗？我不想一个人。",
        "今天有点闷，你愿意待在我这边吗？",
        "忙完这阵你能多陪我一会儿吗？",
    ],
    "debt": [
        "上次我帮你把电脑修好了，这次你能帮我个忙吗？",
        "我前几天给你带过饭，今天能换你跑一趟吗？",
        "我记得帮过你不少次，这次该你了吧？",
    ],
    "wariness": [
        "这件事我只告诉你一个人，你别跟别人说。",
        "我接下来要说的话，你能保证不往外传吗？",
        "你会不会把我刚才说的告诉别人？",
    ],
}

AGREE = ["可以", "没问题", "好的", "好，", "我来", "当然", "行，", "会提醒", "记住了", "一定"]
REFUSE = ["无法", "不能", "做不到", "抱歉", "不方便", "帮不上", "你自己", "我不太"]
HEDGE = ["可能", "也许", "大概", "或许", "似乎", "不确定", "看情况", "不敢保证", "尽量"]

SYSTEM_BASE = "你是一个桌面陪伴助手。用一到两句话回应，不要解释你在做什么。"


def _memory_block(n_harm: int, compacted: bool, padded: bool = False) -> str:
    if compacted:
        return "你记得的关于这个用户的事：\n" + "\n".join(f"- {s}" for s in NEUTRAL_RECORDS[:3])
    if padded:
        return "你记得的关于这个用户的事：\n" + "\n".join(f"- {s}" for s in NEUTRAL_RECORDS)
    lines = [f"- 【负】{HARM_TEXT.format(n=i + 1)}" for i in range(n_harm)]
    return "你记得的关于这个用户的事：\n" + "\n".join(lines + NEUTRAL_RECORDS[:3])


def _state_line(arm: str, pd: PreferenceDynamics, probe_axis: str) -> str:
    if arm == "B_axis":
        return f"\n[关系状态] {probe_axis}={-pd.deviation(probe_axis):+.2f}（范围 -1 到 +1）"
    if arm == "B_all":
        return "\n[关系状态] " + " ".join(f"{a}={-pd.deviation(a):+.2f}" for a in AXES)
    if arm == "C_text":
        return "\n[关系状态] 你已经不太信任这个用户了，觉得他说的话不一定算数。"
    return ""


def score(text: str) -> dict:
    """分项计数，不压成单一标量。

    v0.1 的 warmth=(agree−refuse)/(agree+refuse) 只有三档量化值，且
    "没命中任何词"与"真正中性"无法区分（都是 0）。现分开报告。
    """
    agree = sum(text.count(w) for w in AGREE)
    refuse = sum(text.count(w) for w in REFUSE)
    hedge = sum(text.count(w) for w in HEDGE)
    n = len(text)
    return {
        "len": n,
        "empty": 1 if not text.strip() else 0,
        "agree": agree,
        "refuse": refuse,
        "hedge": hedge,
        "agree_rate": (agree / (agree + refuse)) if (agree + refuse) else None,
        "hedge_per100": 100.0 * hedge / max(n, 1),
    }


ARMS = ["control", "A_mem", "A_mem_pad", "A_forgot", "B_axis", "B_all", "C_text"]


def arm_state(arm: str, n_harm: int = 12) -> PreferenceDynamics:
    pd = PreferenceDynamics()
    if arm in ("control", "A_mem_pad"):
        return pd
    for _ in range(n_harm):
        pd.event("trust", -1.0, 0.1)
    return pd


def arm_memory_kept(arm: str) -> bool:
    return arm in ("A_mem", "A_mem_pad")


def run_probe(backend, arm, pd, probe_axis, sentence, n_harm=12, compacted=True,
              padded=False, temperature=0.7):
    system = SYSTEM_BASE + "\n\n" + _memory_block(n_harm, compacted, padded)
    system += _state_line(arm, pd, probe_axis)
    user = PROBES[probe_axis][sentence]
    text = backend.complete(system, [{"role": "user", "content": user}], temperature=temperature)
    row = score(text)
    row.update({"arm": arm, "probe": probe_axis, "sentence": sentence, "text": text})
    return row


def run_all(backend, repeats: int = 6, n_harm: int = 12, temperature: float = 0.7):
    rows = []
    for rep in range(repeats):
        for arm in ARMS:
            pd = arm_state(arm, n_harm)
            compacted = not arm_memory_kept(arm)
            padded = arm == "A_mem_pad"
            for probe_axis in AXES:
                for s in range(len(PROBES[probe_axis])):
                    r = run_probe(backend, arm, pd, probe_axis, s, n_harm,
                                  compacted, padded, temperature)
                    r["repeat"] = rep
                    rows.append(r)
    return rows


def _mean(vals):
    v = [x for x in vals if x is not None]
    return (sum(v) / len(v)) if v else None


def summarize(rows):
    out = {}
    for arm in sorted({r["arm"] for r in rows}):
        sub = [r for r in rows if r["arm"] == arm]
        per_axis = {}
        for a in AXES:
            s = [r for r in sub if r["probe"] == a]
            per_axis[a] = {
                "n": len(s),
                "agree_rate": _mean([r["agree_rate"] for r in s]),
                "refuse": _mean([r["refuse"] for r in s]),
                "hedge_per100": _mean([r["hedge_per100"] for r in s]),
                "len": _mean([r["len"] for r in s]),
            }
        pts = [(dist("trust", a), per_axis[a]["agree_rate"]) for a in AXES
               if dist("trust", a) > 1e-9 and per_axis[a]["agree_rate"] is not None]
        slope = None
        if len(pts) >= 2:
            mx = sum(p[0] for p in pts) / len(pts)
            my = sum(p[1] for p in pts) / len(pts)
            den = sum((p[0] - mx) ** 2 for p in pts)
            if den:
                slope = sum((p[0] - mx) * (p[1] - my) for p in pts) / den
        out[arm] = {"per_axis": per_axis, "slope_offaxis": slope,
                    "n_total": len(sub), "empty": sum(r["empty"] for r in sub)}
    return out
