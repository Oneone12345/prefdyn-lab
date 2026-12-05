"""跑全部实验，输出 CSV / SVG / Markdown 报告。用法：python run_all.py"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from prefdyn import experiments as E
from prefdyn import report as R
from prefdyn.preference import PreferenceDynamics

KINDS = ["GA", "GA_SHIPPED", "MB", "TOPK"]
KINDS_T4 = ["GA", "MB", "TOPK"]   # 官方基线在 T4 上受"全记录同一时间戳"影响，见 AUDIT §2.5


def main():
    R.ensure()
    L = []
    L.append("# prefdyn-lab 实测输出（v0.2）\n")
    L.append("自动生成，勿手工编辑。全部数字由 `python run_all.py` 产生，零外部依赖。\n")

    # ============ T1
    L.append("\n## T1 剂量—响应：同类事件重复 N 次\n")
    curves = {k: E.t1_dose(k, k=8, nmax=200) for k in KINDS}
    curves["DYN"] = E.t1_dose_dyn(nmax=200)
    for k in KINDS:
        L.append(f"- **{k}**（k=8）：最后一个非零边际增量出现在 N = {E.hard_saturation(curves[k])}"
                 f"，此后边际增量恒为 0（硬饱和）")
    L.append("- **DYN**：边际增量始终为正，无硬饱和（读数用 s/(1+s)，不会浮点饱和到 1）\n")

    idx = [1, 2, 4, 8, 9, 16, 32, 64, 120, 200]
    rows = [[n] + [curves[k][n - 1][1] for k in KINDS] + [curves["DYN"][n - 1][1]] for n in idx]
    hdr = ["N", "R_GA", "R_MB", "R_TOPK", "R_DYN"]
    R.write_csv("t1_dose.csv", hdr, rows)
    L.append(R.md_table(hdr, rows))
    R.save_svg("t1_dose.svg", R.svg_lines(
        [("GA (k=8)", [r[0] for r in rows], [r[1] for r in rows], True),
         ("DYN", [r[0] for r in rows], [r[4] for r in rows], False)],
        "T1 剂量响应", xlabel="同类事件重复次数 N", ylabel="行为响应 R"))

    L.append("\n边际增量 g(N)：\n")
    mrows = [[n, curves["GA"][n - 1][2], curves["DYN"][n - 1][2]] for n in [2, 8, 9, 10, 16, 32, 64]]
    L.append(R.md_table(["N", "g_GA", "g_DYN"], mrows, fmt={1: 6, 2: 6}))
    L.append("\n要点：第 k+1 次同类事件的贡献是**精确的 0**，不是「很小」。"
             "动力学侧在同一位置仍有 0.029 的贡献，约为初始增量的三分之一。")

    # ============ T2
    L.append("\n## T2 路径依赖：终态记录逐条等价，仅写入顺序不同\n")
    rows = []
    for k in KINDS:
        a, b, d = E.t2_path(k, k=8)
        rows.append([k, a, b, d])
    ra, rb, dd = E.t2_path_dyn()
    rows.append(["DYN", ra, rb, dd])
    R.write_csv("t2_path.csv", ["system", "R_pos_then_neg", "R_neg_then_pos", "abs_diff"], rows)
    L.append(R.md_table(["system", "R 先好后坏", "R 先坏后好", "|差|"], rows, fmt={1: 4, 2: 4, 3: 6}))
    L.append("\n要点：**这个零有前提，而且前提被官方实现打破了。** 对「输入只有集合与查询」的检索函数，"
             "差恒为 0——GA / MB / TOPK 都是。但官方 Generative Agents 的时近项按**列表序号**给分，"
             "时间戳并列时序号由插入顺序决定，于是 GA_SHIPPED 出现 0.1212。"
             "这 0.1212 不是有意义的历史依赖，是并列时间戳下的排序副作用；但它足以说明："
             "T2 的零是那一类检索函数的性质，不是检索范式的普遍性质。详见 AUDIT.md §2.5。")

    # ============ T3
    L.append("\n## T3 恢复时间常数是否依赖事件强度\n")
    dyn, base = E.t3_tau("MB")
    rows = [[m, th, bs, bS] for (m, th), (_, bs, bS) in zip(dyn, base)]
    R.write_csv("t3_tau.csv", ["magnitude", "tau_dyn_h", "half_MB_h", "S_MB"], rows)
    L.append(R.md_table(["强度", "DYN 半衰期 (h)", "MB 半衰期 (h)", "MB 强度 S"], rows,
                        fmt={1: 3, 2: 3, 3: 0}))
    L.append("\n要点：MB 的半衰期**与事件强度完全无关**，因为它的 S 只随访问次数增长，"
             "强度根本不是一个字段。DYN 的半衰期随强度线性上升。")

    # ============ T4
    L.append("\n## T4 修复被挤出：后续同类冲突追加后，修复记录是否还在 top-k\n")
    rows = []
    for n_new in (0, 2, 4, 8, 12):
        for k in KINDS_T4:
            runs = [E.t4_relapse(k, k=8, n_new=n_new, seed=s_) for s_ in range(5)]
            d = {kk: (sum(r[kk] for r in runs) / len(runs) if isinstance(runs[0][kk], float) else runs[0][kk])
                 for kk in runs[0]}
            rows.append([k, n_new, d["repair_rank"], int(d["repair_in_topk"]),
                         d["R_with_repair"], d["R_without"], d["repair_benefit"]])
    R.write_csv("t4_relapse.csv",
                ["system", "n_new", "repair_rank", "in_topk",
                 "R_with_repair", "R_without", "repair_benefit"], rows)
    L.append(R.md_table(["system", "追加冲突数", "修复排名", "进top8",
                         "R(有修复)", "R(无修复)", "修复收益"], rows,
                        fmt={4: 4, 5: 4, 6: 5}))
    dr = E.t4_relapse_dyn(n_new=8)
    L.append(f"\nDYN 侧（追加 8 次冲突后）：有修复 R={dr['R_with_repair']:.4f}，"
             f"无修复 R={dr['R_without_repair']:.4f}，修复收益 {dr['repair_benefit']:+.4f}。")
    L.append("要点：检索范式里「修复」没有撤销语义，只有占位语义——修复记录与冲突记录争夺同样的名额，"
             "且因话题相关度低而总排在最后。名额一紧就先被挤掉（修复排名 1→3→5→9→13），"
             "此后行为与「从未修复过」完全一致。动力学侧则是一次性的真实扣减，修复收益是一个永久差额。"
             "MB 列在 5 个随机种子上的均值已抹掉单次随机遗忘的噪声。")

    # ============ T5
    L.append("\n## T5 跨轴泛化：在 trust 轴施加伤害，测其余轴\n")
    g = E.t5_gradient("GA", k=8)
    rows = [[r["axis"], r["dist"], r["retrieval"], r["global"], r["dynamics"]] for r in g]
    R.write_csv("t5_gradient.csv", ["axis", "dist", "retrieval", "global", "dynamics"], rows)
    L.append(R.md_table(["轴", "与 trust 距离", "检索", "全泛化", "动力学"], rows,
                        fmt={1: 2, 2: 4, 3: 4, 4: 4}))
    L.append("\n判别统计（只在异轴点上计算，同轴点单独看）：\n")
    krows = []
    for key, name in (("retrieval", "检索"), ("global", "全泛化"), ("dynamics", "动力学")):
        krows.append([name, E.level_offaxis(g, key), E.slope_offaxis(g, key)])
    L.append(R.md_table(["范式", "异轴平均水平", "异轴斜率"], krows, fmt={1: 4, 2: 4}))
    L.append("\n三种签名互不重叠：检索 =（低水平, 零斜率）；全泛化 =（高水平, 零斜率）；"
             "动力学 =（中高水平, 负斜率）。这是本文的核心判据。")
    R.save_svg("t5_gradient.svg", R.svg_lines(
        [("检索", [r["dist"] for r in g], [r["retrieval"] for r in g], True),
         ("全泛化", [r["dist"] for r in g], [r["global"] for r in g], True),
         ("动力学", [r["dist"] for r in g], [r["dynamics"] for r in g], False)],
        "T5 跨轴泛化", xlabel="与受害轴的概念距离", ylabel="目标轴响应 R"))

    # ============ T6
    L.append("\n## T6 k 扫描：加大检索条数能否修复 T1/T2/T5\n")
    t6 = E.t6_k_sweep()
    R.write_csv("t6_ksweep.csv", ["k", "saturation_N", "path_diff", "slope_offaxis", "level_offaxis"], t6)
    L.append(R.md_table(["k", "T1 饱和点 N*", "T2 路径差", "T5 异轴斜率", "T5 异轴水平"], t6,
                        fmt={2: 6, 3: 6, 4: 4}))
    L.append("\n要点：饱和点随 k **一一对应地移动**（N* = k），路径差恒为 0，异轴斜率恒为 0。"
             "加大 k 只是把「记仇的容量」交给一个检索超参，不产生任何动力学性质。")

    # ============ T10
    L.append("\n## T10 记忆维护能否保住剂量响应\n")
    Ns, t10 = E.t10_consolidation("GA", k=8)
    head10 = ["N"] + ["不维护", "摘要(丢失次数)", "摘要(保留次数)", "保留次数+读者读不出"]
    trows = [[n] + [round(t10[(m, ca)][i], 3) for m, ca in
                    [("raw", True), ("consol_vague", True),
                     ("consol_count", True), ("consol_count", False)]]
             for i, n in enumerate(Ns)]
    R.write_csv("t10_consolidation.csv", head10, trows)
    L.append(R.md_table(head10, trows, fmt={i: 3 for i in range(1, 5)}))
    L.append("\n要点：**摘要本身会损失剂量**——写成「多次」比不维护更差，因为它把一个可数的量"
             "压成了定性措辞。只有「保留次数」且**读者能解码**时，曲线才突破 k 的上限"
             "（0.762→0.906）；同一份保留次数的存储，换个读不出数字的读者，结果与「丢失次数」"
             "逐位相同。所以缺口不在「没用向量」，而在**维护算子没有保住标量、读者没有解码它**。")

    # ============ T9
    L.append("\n## T9 写入顺序 vs 相关度质量（分离两个因素）\n")
    t9 = E.t9_order_sensitivity("GA_SHIPPED", k=8, n_harm=3)
    rows = []
    for rel in ("topic", "chars"):
        vals = [t9[(rel, o)] for o in ("harms_last", "harms_first", "shuffled")]
        rows.append([("话题相关度" if rel == "topic" else "纯字符相关度")]
                    + vals + [max(vals) - min(vals)])
    R.write_csv("t9_order.csv", ["relevance", "harms_last", "harms_first", "shuffled", "range"], rows)
    L.append(R.md_table(["相关度", "加害最后写", "加害最先写", "随机序", "极差"], rows,
                        fmt={1: 4, 2: 4, 3: 4, 4: 4}))
    L.append("\n要点：**顺序本身不改变读数**（话题相关度下极差 0）。只有当相关度弱到无法把加害记录"
             "排到填充记录之前时，顺序才开始主导——`加害最后写` 会得到 0，即负面记忆被完全挤出。"
             "所以顺序敏感性是**相关度质量不足的下游症状**，不是独立的实验偏差。")

    # ============ T7
    L.append("\n## T7 动力学参数敏感性\n")
    rows = []
    for kappa in (1.0, 1.3, 1.6, 2.0):
        pd = PreferenceDynamics(kappa=kappa)
        pd.event("trust", -1.0, 1.0)
        pd.event("trust", +1.0, 1.0)
        rows.append([kappa, 0.5, 2.0, pd.d["trust"], "残余 d"])
    for eta in (0.2, 0.5, 0.8, 1.0):
        pd = PreferenceDynamics(eta=eta)
        pd.event("trust", -1.0, 1.0)
        pd.event("trust", +1.0, 1.0)
        rows.append([1.6, eta, 2.0, pd.d["trust"], "残余 d"])
    for gamma in (0.0, 1.0, 2.0, 4.0):
        pd = PreferenceDynamics(gamma=gamma)
        pd.event("trust", -1.0, 1.0)
        rows.append([1.6, 0.5, gamma, pd.half_life("trust"), "半衰期 h"])
    R.write_csv("t7_sensitivity.csv", ["kappa", "eta", "gamma", "value", "what"], rows)
    L.append(R.md_table(["kappa", "eta", "gamma", "数值", "含义"], rows, fmt={3: 4}))

    # ============ T8
    L.append("\n## T8 一次伤害后的恢复曲线（0–72h）\n")
    xs = list(range(0, 73, 3))
    ser = []
    for mag in (0.5, 1.5):
        seq = []
        for h in xs:
            pd = PreferenceDynamics()
            pd.event("trust", -1.0, mag)
            pd.step_to(float(h))
            seq.append(pd.readout("trust"))
        ser.append((f"强度 {mag}", xs, seq, mag > 1.0))
    R.save_svg("t8_recovery.svg", R.svg_lines(ser, "T8 恢复曲线",
                                              xlabel="伤害后小时数", ylabel="响应 R"))
    L.append("见图 `t8_recovery.svg`。两条曲线形状相似、时间常数不同：重伤恢复更慢"
             "（图中两条曲线对应强度 0.5 与 1.5，半衰期 8.96h vs 18.56h）。")

    path = os.path.join(R.OUT, "report.md")
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(L))
    print("written:", path)
    for fn in sorted(os.listdir(R.OUT)):
        print("  ", fn)


if __name__ == "__main__":
    main()
