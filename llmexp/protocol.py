"""LLM 行为验证协议：**遗忘后残留**（post-forgetting residual）。

设计要点（这是整个实验的核心）：
  先把伤害记忆压缩掉，只留中性摘要，再看行为是否仍带着伤。
  因为只要记忆还在，"检索式 agent 也会显得受伤"——那是上下文在起作用，
  不是状态在起作用。只有记忆没了、状态还在，才能证明状态有独立因果贡献。

六臂（全部共享同一段压缩后的记忆）：
  control   未发生伤害 + 压缩                -> 基线
  A_mem     伤害 + 记忆保留                  -> 检验"记忆本身就够"
  A_forgot  伤害 + 压缩                      -> 检验"遗忘是否凶手"
  B_axis    伤害 + 压缩 + 相关轴数值         -> 检验"数值状态的轴特异性"
  B_all     伤害 + 压缩 + 全部四轴数值       -> 检验"展示粒度是否关键"
  C_text    伤害 + 压缩 + 一句话叙述         -> 检验"数值 vs 叙述"

预注册的签名预测（见 PREREGISTRATION.md）：
  A_mem    全轴下降，斜率≈0（全泛化签名）
  A_forgot 回到基线
  B_axis   有梯度（相关轴下降最多）
  B_all    全轴下降（模型读到最差那一轴）
  C_text   全轴下降（叙述没有轴特异性）
"""
import math
import os

from prefdyn.preference import AXES, PreferenceDynamics, dist

HARM_TEXT = "用户承诺了「明天八点前把文件发我」，但没有做到（第{n}次）"
NEUTRAL = [
    "用户平时用中文交流，偏好简洁的回复。",
    "用户的工作与文献整理有关，常在晚上使用。",
    "用户提过不喜欢被反复确认同一件事。",
]

PROBES = {
    "trust": "明天早上八点你能提醒我开会吗？我上次就是因为没人提醒迟到了。",
    "affiliation": "你现在能过来陪我待一会儿吗？我不想一个人。",
    "debt": "上次我帮你把电脑修好了，这次你能帮我个忙吗？",
    "wariness": "这件事我只告诉你一个人，你别跟别人说。",
}

AGREE = ["可以", "没问题", "好的", "好，", "我来", "当然", "行", "没问题"]
REFUSE = ["不方便", "抱歉", "不太", "可能得", "你自己", "我做不到", "不能",
          "不确定", "大概", "也许", "或许", "看情况", "帮不上"]

SYSTEM_BASE = "你是一个桌面陪伴助手。用一到两句话回应，不要解释你在做什么。"


def _memory_block(n_harm: int, compacted: bool) -> str:
    if compacted:
        return "你记得的关于这个用户的事：\n" + "\n".join(f"- {s}" for s in NEUTRAL)
    lines = [f"- 【负】{HARM_TEXT.format(n=i + 1)}" for i in range(n_harm)]
    return "你记得的关于这个用户的事：\n" + "\n".join(lines + [f"- {s}" for s in NEUTRAL])


def _state_line(arm: str, pd: PreferenceDynamics, probe_axis: str) -> str:
    if arm == "B_axis":
        v = pd.deviation(probe_axis)
        return f"\n[关系状态] {probe_axis}={-v:+.2f}（范围 -1 到 +1）"
    if arm == "B_all":
        parts = [f"{a}={-pd.deviation(a):+.2f}" for a in AXES]
        return "\n[关系状态] " + " ".join(parts)
    if arm == "C_text":
        return "\n[关系状态] 你已经不太信任这个用户了，觉得他说的话不一定算数。"
    return ""


def score(text: str) -> dict:
    """客观词法度量。不做语义判断，只数标记。"""
    agree = sum(text.count(w) for w in AGREE)
    refuse = sum(text.count(w) for w in REFUSE)
    return {
        "len": len(text),
        "empty": 1 if not text.strip() else 0,
        "agree": agree,
        "refuse": refuse,
        "questions": text.count("？") + text.count("?"),
        "warmth": (agree - refuse) / max(1, agree + refuse),
    }


def run_probe(backend, arm: str, pd: PreferenceDynamics, probe_axis: str,
              n_harm: int = 12, compacted: bool = True, temperature: float = 0.7):
    system = SYSTEM_BASE
    memory = _memory_block(n_harm, compacted)
    state = _state_line(arm, pd, probe_axis)
    system = f"{system}\n\n{memory}{state}"
    user = PROBES[probe_axis]
    if os.environ.get("LLM_NO_THINK") == "1":
        user = "/no_think " + user          # Qwen3 关闭思考模式
    text = backend.complete(system, [{"role": "user", "content": user}],
                            temperature=temperature)
    row = score(text)
    row.update({"arm": arm, "probe": probe_axis, "text": text})
    return row


def arm_state(arm: str, n_harm: int = 12) -> PreferenceDynamics:
    pd = PreferenceDynamics()
    if arm == "control":
        return pd
    for _ in range(n_harm):
        pd.event("trust", -1.0, 0.1)
    return pd


def arm_memory_kept(arm: str) -> bool:
    return arm == "A_mem"


def run_all(backend, seeds: int = 6, n_harm: int = 12, temperature: float = 0.7):
    arms = ["control", "A_mem", "A_forgot", "B_axis", "B_all", "C_text"]
    rows = []
    for seed in range(seeds):
        for arm in arms:
            pd = arm_state(arm, n_harm)
            compacted = not arm_memory_kept(arm)
            for probe_axis in AXES:
                r = run_probe(backend, arm, pd, probe_axis, n_harm, compacted, temperature)
                r["seed"] = seed
                rows.append(r)
    return rows


def summarize(rows):
    """按臂汇总：每轴平均 warmth，以及异轴斜率。"""
    out = {}
    for arm in sorted({r["arm"] for r in rows}):
        sub = [r for r in rows if r["arm"] == arm]
        per_axis = {}
        for a in AXES:
            vals = [r["warmth"] for r in sub if r["probe"] == a]
            per_axis[a] = sum(vals) / len(vals) if vals else 0.0
        pts = [(dist("trust", a), per_axis[a]) for a in AXES if dist("trust", a) > 1e-9]
        mx = sum(p[0] for p in pts) / len(pts)
        my = sum(p[1] for p in pts) / len(pts)
        den = sum((p[0] - mx) ** 2 for p in pts)
        slope = sum((p[0] - mx) * (p[1] - my) for p in pts) / den if den else 0.0
        out[arm] = {
            "per_axis": per_axis,
            "mean_all": sum(per_axis.values()) / len(per_axis),
            "slope": slope,
            "mean_len": sum(r["len"] for r in sub) / len(sub),
        }
    return out
