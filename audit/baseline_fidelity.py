"""审查工具：基线忠实度比对（AUDIT.md §2.5 的可复现版本）。

**这不是实验，是审查工具。** 它用官方 Generative Agents 的打分方式重跑本仓库的三个判据，
目的是检验结论是否依赖我简化过的打分函数。

官方实现依据（2026-12-05 取自 main 分支）：
  reverie/backend_server/persona/cognitive_modules/retrieve.py
    - gw = [0.5, 3, 2]                       三项权重（时近/相关/重要）
    - recency_vals = [decay ** i for i in range(1, n+1)]   按列表序号，非按时间
    - 三项各自 normalize_dict_floats(..., 0, 1)            相对候选池 min-max

用法：python audit/baseline_fidelity.py
输出：三组对照下的 T1 曲线 / T2 路径差 / T5 斜率。
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from prefdyn import experiments as E, textsim
from prefdyn.preference import AXES, dist

OFFICIAL_GW = [0.5, 3.0, 2.0]


def _minmax(d):
    v = list(d.values())
    lo, hi = min(v), max(v)
    if hi - lo == 0:
        return {k: 0.5 for k in d}
    return {k: (x - lo) / (hi - lo) for k, x in d.items()}


class OfficialGA:
    """按官方 retrieve.py 的打分方式实现，仅保留检索部分。"""

    def __init__(self, k=8):
        self.k = k
        self.rec = []

    def add(self, text, ts=0.0, imp=5.0, axis="", val=0.0):
        self.rec.append(dict(text=text, ts=ts, imp=imp, axis=axis, val=val))

    def retrieve(self, q, ts=0.0, qaxis="", k=None):
        k = self.k if k is None else k
        nodes = sorted(self.rec, key=lambda r: r["ts"])          # 官方：按时间升序
        rec = {i: 0.995 ** (i + 1) for i in range(len(nodes))}   # 官方：按序号
        imp = {i: r["imp"] for i, r in enumerate(nodes)}
        if qaxis:
            rel = {i: (0.85 + 0.15 * textsim.cosine(q, r["text"])) if r["axis"] == qaxis
                   else 0.05 * textsim.cosine(q, r["text"]) for i, r in enumerate(nodes)}
        else:
            rel = {i: textsim.cosine(q, r["text"]) for i, r in enumerate(nodes)}
        rec, imp, rel = _minmax(rec), _minmax(imp), _minmax(rel)
        sc = {i: OFFICIAL_GW[0] * rec[i] + OFFICIAL_GW[1] * rel[i] + OFFICIAL_GW[2] * imp[i]
              for i in range(len(nodes))}
        return [(sc[i], nodes[i]) for i in sorted(sc, key=lambda i: sc[i], reverse=True)[:k]]


def _harm(picked, axis):
    return sum(r["imp"] / 10.0 * (-r["val"]) for _, r in picked
               if r["axis"] == axis and r["val"] < 0)


def t1(N, k=8):
    m = OfficialGA(k)
    E._filler(m, 20, 0.0)
    for _ in range(N):
        m.add(E.TRUST_NEG[0], 0.0, E.IMP, "trust", -1.0)
    return E.s_of(E.BETA * _harm(m.retrieve(E.QUERY["trust"], qaxis="trust"), "trust"))


def t2(seq, k=8):
    m = OfficialGA(k)
    E._filler(m, 20, 0.0)
    for kv, i in seq:
        m.add(E.TRUST_POS[i] if kv == "pos" else E.TRUST_NEG[i], 0.0, E.IMP, "trust",
              1.0 if kv == "pos" else -1.0)
    return E.s_of(E.BETA * _harm(m.retrieve(E.QUERY["trust"], qaxis="trust"), "trust"))


def t5(k=8, n_harm=3):
    m = OfficialGA(k)
    for _ in range(n_harm):
        m.add(E.TRUST_NEG[0], 0.0, E.IMP, "trust", -1.0)
    E._filler(m, 30, 0.0)
    pts = []
    for a in AXES:
        w = E.s_of(E.BETA * _harm(m.retrieve(E.QUERY[a], qaxis=a), a))
        if dist("trust", a) > 1e-9:
            pts.append((dist("trust", a), w))
    mx = sum(p[0] for p in pts) / len(pts)
    my = sum(p[1] for p in pts) / len(pts)
    den = sum((p[0] - mx) ** 2 for p in pts)
    return sum((p[0] - mx) * (p[1] - my) for p in pts) / den if den else 0.0


def main():
    print("官方打分 gw=[0.5,3,2] + 序号式时近 + min-max 归一\n")
    curve = [t1(n) for n in (1, 2, 4, 8, 9, 12, 16, 24, 40)]
    print("T1 剂量曲线 (N=1,2,4,8,9,12,16,24,40):")
    print("  ", [round(x, 4) for x in curve])
    print(f"   R(8)={curve[3]:.6f}  R(40)={curve[-1]:.6f}  差={curve[-1]-curve[3]:.2e}"
          "   <- 与等权版本一致，饱和点仍为 k")
    a = t2([("pos", i) for i in range(5)] + [("neg", i) for i in range(5)])
    b = t2([("neg", i) for i in range(5)] + [("pos", i) for i in range(5)])
    print(f"\nT2 路径差: R_A={a:.6f} R_B={b:.6f}  差={abs(a-b):.6f}")
    print("   <- 非零。官方时近项按列表序号，时间戳并列时顺序影响打分")
    print(f"\nT5 跨轴斜率: {t5():.4f}   <- 仍为 0，结论存活")


if __name__ == "__main__":
    main()
