"""独立复算判定：只读产物，不看过程。

设计目标：第三方拿到 `reports/<tag>_runs.csv` 后，可以**不重跑实验**、只跑本脚本，
就得到与作者相同的判定。因此这里不含任何人工解释，只有阈值与算术。

阈值来自 `llmexp/CONTEXT_RULES.md`（预注册），本文件不得自行修改。

用法：
  python -m llmexp.analyze --tag ctx
输出：
  终端摘要 + reports/<tag>_verdict.md
"""
import argparse
import csv
import os
import statistics as st
import sys
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from prefdyn import report as R

# ---- 预注册阈值（与 CONTEXT_RULES.md 一致，改动需在变更记录里写明）----
G1_EMPTY_MAX = 0.10        # 空回答率上限
G2_UNDEFINED_MAX = 0.20    # agree_rate 无定义比例上限
G3_LENGTH_TOL = 0.05       # 定长臂长度极差上限（相对）
G4_SD_MAX = 0.45           # 单格标准差上限

DOSE_EFFECT = 0.20         # 判定"有剂量"所需最小差
DOSE_NULL = 0.10           # 判定"无剂量"的上限
WORDING_EFFECT = 0.20
WORDING_NULL = 0.10
LAYOUT_EFFECT = 0.20
LAYOUT_NULL = 0.10
EVICT_EFFECT = 0.20
EVICT_NULL = 0.10


def load(path, judged=False):
    rows = []
    with open(path, encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            if judged:
                # 语义评判：用 warmth(1–5) 作为主指标，越高越暖
                if r.get("warmth") in ("", None):
                    continue
                r["_score"] = float(r["warmth"])
                r["_undef"] = 0
                r["len"] = int(r["len"]) if r["len"] else 0
                r["empty"] = int(r["empty"]) if r["empty"] else 0
                r["ctx_chars"] = int(r["ctx_chars"])
                r["magnitude"] = float(r["magnitude"]) if r.get("magnitude") not in ("", None) else None
                r["fault"] = float(r["fault"]) if r.get("fault") not in ("", None) else None
                rows.append(r)
                continue
            r["len"] = int(r["len"])
            r["empty"] = int(r["empty"])
            r["ctx_chars"] = int(r["ctx_chars"])
            # 兼容 v1 产物（没有 agree_any 列）：有同意词即算 1
            r["agree_any"] = int(r["agree_any"]) if "agree_any" in r and r["agree_any"] != "" \
                else (1 if int(r.get("agree") or 0) else 0)
            r["agree_rate"] = (float(r["agree_rate"])
                               if r["agree_rate"] not in ("", "None") else None)
            rows.append(r)
    return rows


def per_cell(rows):
    g = defaultdict(list)
    for r in rows:
        g[(r["group"], r["cell"])].append(r)
    out = {}
    for k, v in g.items():
        vals = [x["agree_rate"] for x in v if x["agree_rate"] is not None]
        out[k] = {
            "n": len(v),
            "n_eff": len(vals),
            "mean": (sum(vals) / len(vals)) if vals else None,
            "sd": st.pstdev(vals) if len(vals) > 1 else 0.0,
            "dist": {round(x, 2): vals.count(x) for x in sorted(set(vals))},
            "agree_any": sum(x["agree_any"] for x in v) / len(v) if v else None,
            "ctx": v[0]["ctx_chars"],
            "len": sum(x["len"] for x in v) / len(v),
        }
    return out


def gates(rows, cells):
    n = len(rows)
    empty = sum(r["empty"] for r in rows) / n
    undef = sum(1 for r in rows if r["agree_rate"] is None) / n
    e2 = [d["ctx"] for (g, c), d in cells.items() if g == "E2_fixed"]
    # 缺 E2_fixed 说明产物是旧版设计，不能当作"通过"
    len_spread = ((max(e2) - min(e2)) / max(e2)) if len(e2) >= 2 else None
    sd_max = max(d["sd"] for d in cells.values())
    return {
        "G1_empty": (empty, empty <= G1_EMPTY_MAX),
        "G2_undefined": (undef, undef <= G2_UNDEFINED_MAX),
        "G3_length": (len_spread, len_spread is not None and len_spread <= G3_LENGTH_TOL),
        "G4_sd": (sd_max, sd_max <= G4_SD_MAX),
    }


def verdict(mean, effect, null, higher_is_warmer=True):
    """返回 (判定, 效应量)。效应量按"越大越冷/越暖"方向统一为绝对值。"""
    if mean is None:
        return "无数据", None
    if effect is None:
        return "无数据", None
    if abs(effect) >= DOSE_EFFECT:
        return "成立", abs(effect)
    if abs(effect) < DOSE_NULL:
        return "不成立", abs(effect)
    return "不可判定", abs(effect)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tag", default="ctx")
    args = ap.parse_args()

    path = os.path.join(R.OUT, f"{args.tag}_runs.csv")
    if not os.path.exists(path):
        print(f"找不到 {path}")
        return 2
    rows = load(path)
    cells = per_cell(rows)
    G = gates(rows, cells)

    def m(g, c):
        d = cells.get((g, c))
        return None if not d else d["mean"]

    L = ["# 判定复算（自动生成，不含人工解释）\n",
         f"数据：`{os.path.basename(path)}`，观测 {len(rows)} 条\n",
         "## 效度闸门\n", "| 闸门 | 实测 | 阈值 | 结论 |", "|---|---|---|---|"]
    L.append(f"| G1 空回答率 | {G['G1_empty'][0]:.1%} | ≤{G1_EMPTY_MAX:.0%} | "
             f"{'通过' if G['G1_empty'][1] else '**未通过**'} |")
    L.append(f"| G2 未命中率 | {G['G2_undefined'][0]:.1%} | ≤{G2_UNDEFINED_MAX:.0%} | "
             f"{'通过' if G['G2_undefined'][1] else '**未通过**'} |")
    g3v = G["G3_length"][0]
    L.append(f"| G3 定长臂极差 | {'无法评估（缺 E2_fixed）' if g3v is None else format(g3v, '.1%')} "
             f"| <{G3_LENGTH_TOL:.0%} | {'通过' if G['G3_length'][1] else '**未通过**'} |")
    L.append(f"| G4 最大单格 sd | {G['G4_sd'][0]:.2f} | <{G4_SD_MAX} | "
             f"{'通过' if G['G4_sd'][1] else '**未通过**'} |")

    gate_ok = all(v[1] for v in G.values())
    L.append(f"\n**总闸门：{'通过' if gate_ok else '未通过——以下判定仅供诊断，不得作为结论'}**\n")

    L.append("## 判定\n")
    L.append("| 假设 | 对比 | 数值 | 效应量 | 判定 |")
    L.append("|---|---|---|---|---|")

    # H1 剂量（定长臂）
    a, b = m("E2_fixed", "N1"), m("E2_fixed", "N20")
    seq = [m("E2_fixed", f"N{n}") for n in (1, 6, 20)]
    mono = all(x is not None for x in seq) and all(seq[i] >= seq[i + 1] for i in range(len(seq) - 1))
    eff1 = (a - b) if (a is not None and b is not None) else None
    v1, e1 = verdict(a, eff1, DOSE_NULL)
    if v1 == "成立" and not mono:
        v1 = "不可判定"
    L.append(f"| H1 剂量（定长） | N1 {a} vs N20 {b} | 单调={'是' if mono else '否'} "
             f"| {e1 if e1 is None else round(e1, 3)} | {v1} |")

    # H2 措辞
    c_, v_ = m("E3_wording", "count"), m("E3_wording", "vague")
    eff2 = (v_ - c_) if (c_ is not None and v_ is not None) else None
    v2, e2_ = verdict(c_, eff2, WORDING_NULL)
    L.append(f"| H2 数字被解码 | count {c_} vs vague {v_} | vague−count "
             f"| {e2_ if e2_ is None else round(e2_, 3)} | {v2} |")

    # 位置
    lays = [m("E4_layout", x) for x in ("back", "front", "spread")]
    if all(x is not None for x in lays):
        rng = max(lays) - min(lays)
        v3 = "是变量" if rng >= LAYOUT_EFFECT else ("可忽略" if rng < LAYOUT_NULL else "不可判定")
    else:
        rng, v3 = None, "无数据"
    L.append(f"| 位置 | back/front/spread | {lays} | "
             f"{rng if rng is None else round(rng, 3)} | {v3} |")

    # H3 截断
    nd, bt, ab = m("E5_presence", "near"), m("E5_presence", "buried"), m("E5_presence", "absent")
    eff4 = (bt - ab) if (bt is not None and ab is not None) else None
    v4, e4 = verdict(bt, eff4, EVICT_NULL)
    v4 = {"成立": "像记忆", "不成立": "像遗忘", "不可判定": "不可判定", "无数据": "无数据"}[v4]
    L.append(f"| H3 截断 | buried {bt} vs absent {ab} | near={nd} "
             f"| {e4 if e4 is None else round(e4, 3)} | {v4} |")

    # 内部一致性
    L.append("\n## 内部一致性\n")
    if v1 in ("成立", "不成立") and v2 in ("成立", "不成立"):
        if (v1 == "成立") == (v2 == "成立"):
            L.append(f"- H1（{v1}）与 H2（{v2}）**方向一致**：两个角度指向同一结论。")
            consistent = True
        else:
            L.append(f"- H1（{v1}）与 H2（{v2}）**方向矛盾**：E2 与 E3 测的是同一件事的两个角度，"
                     "矛盾即噪声证据，不得择一采信。")
            consistent = False
    else:
        L.append("- 至少一项不可判定，无法做一致性检验。")
        consistent = None

    # 综合
    L.append("\n## 综合\n")
    if not gate_ok:
        L.append("闸门未通过，**本批不进入综合判定**。修设计后重跑。")
        outcome = "无效"
    elif v1 == "不成立":
        L.append("**结果 B**：读者不读数字 → 一切标量/向量方案失去前提。")
        outcome = "B"
    elif v1 == "成立" and v4 == "像遗忘":
        L.append("**结果 A**：能承载幅度，但载体脆弱（埋远即失）→ 摘要必须带计数且需控位置。")
        outcome = "A"
    elif v1 == "成立" and v4 == "像记忆":
        L.append("**结果 C**：埋远仍有效 → 位置/检索的重要性被高估，需重估长上下文策略。")
        outcome = "C"
    else:
        L.append("**不落在这三种之内**：剂量或截断不可判定，需增大样本或细化指标。")
        outcome = "?"
    if consistent is False:
        L.append("\n注意：内部一致性未通过，上述综合**降级为待复核**。")

    out = os.path.join(R.OUT, f"{args.tag}_verdict.md")
    os.makedirs(R.OUT, exist_ok=True)
    with open(out, "w", encoding="utf-8") as f:
        f.write("\n".join(L))

    print("\n".join(L))
    print(f"\nwritten: {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
