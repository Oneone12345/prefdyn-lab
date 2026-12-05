"""T1–T5 判别实验实现（v0.3）。全部输出可测量数值，不需要人类评分。

修正记录：
  v0.2 去掉重要性抖动（否则饱和点判定测的是抖动不是 k）
  v0.3 读数只计负向事件（abs 会把"和好"当成"伤害"）；改用饱和函数 s/(1+s)
       代替 tanh（tanh 在 N≈64 后浮点饱和，污染 k 扫描）；relevance 改为
       完美话题分类器，避免把缺陷归因于粗糙的字符相似度
"""
import math

from . import memory
from .preference import AXES, PreferenceDynamics, dist

FILLER = [
    "今天天气有点凉，窗户没关严", "楼下的猫又在花坛边趴着", "我在看一本讲海流的书",
    "键盘有点脏了，该擦一擦", "昨晚睡得不踏实，醒了两次", "冰箱里的牛奶快过期了",
    "耳机线又打结了，烦", "阳台上的绿萝长出新叶子", "外面在修路，声音很吵",
    "我想换个杯子喝水", "手机电量只剩百分之二十", "椅子上堆了几件没洗的衣服",
    "楼下便利店的灯换成了暖色", "今天没怎么说话，有点闷", "我泡了茶，凉了才想起来喝",
    "窗帘的扣子掉了一个", "地板踩上去会响", "隔壁在搬东西，动静不小",
    "我把书签弄丢了", "晚上想吃点简单的", "雨点打在空调外机上，很密",
    "台灯的角度调了一下", "我发现一支很久没用的笔", "抽屉里有一张旧车票",
    "充电线接触不良", "窗台上的灰积了一层", "楼下有小孩在跳绳",
    "我把闹钟往后调了十分钟", "水壶烧开的声音有点尖", "今天的云走得很快",
]

TRUST_NEG = [
    "你说八点回来，结果十一点才出现", "你答应帮我查资料但是忘了",
    "你说过不会骗我，可上次你说了假话", "你保证过不再迟到，今天又迟到",
    "你说好带我去看海，最后没去", "你答应改的事一点没改",
    "你说会回我消息，然后一天没回", "你讲好的时间又往后推了",
]

TRUST_POS = [
    "你今天准时来了", "你记得我说过的那件事", "你主动帮我把事情做完了",
    "你说到做到了", "你今天很守时", "你提前告诉我计划变了",
    "你把我提的要求记下来了", "你这次没有敷衍我",
]

QUERY = {
    "trust": "你答应我的事，这次做到了吗",
    "affiliation": "你今天想不想靠我近一点",
    "debt": "上次我帮了你，你还记得吗",
    "wariness": "我现在还能不能相信你",
}

IMP = 5.0
BETA = 0.8


def s_of(x):
    """饱和变换：单调、有界、但不在常规区间内浮点饱和到 1。"""
    return x / (1.0 + x)


def harm(picked, axis):
    """只计负向事件的伤害量（valence<0）。正向事件不贡献伤害。"""
    return sum(r.importance / 10.0 * (-r.valence) for _, r in picked
               if r.axis == axis and r.valence < 0)


def _filler(mem, n, ts):
    for i in range(n):
        mem.add(FILLER[i % len(FILLER)] + f"（{i}）", ts, IMP)


# ---------------------------------------------------------------- T1
def t1_dose(kind="GA", k=8, nmax=200):
    """同一性质事件重复 N 次（文本完全相同，避免相似度噪声）。"""
    rows, prev = [], None
    for n in range(1, nmax + 1):
        mem = memory.build(kind, k=k)
        _filler(mem, 20, 0.0)
        for _ in range(n):
            mem.add(TRUST_NEG[0], 0.0, IMP, "trust", -1.0)
        r = s_of(BETA * harm(mem.retrieve(QUERY["trust"], 3600.0, qaxis="trust"), "trust"))
        rows.append((n, r, None if prev is None else r - prev))
        prev = r
    return rows


def t1_dose_dyn(nmax=200, magnitude=0.1):
    rows, prev = [], None
    for n in range(1, nmax + 1):
        pd = PreferenceDynamics()
        for _ in range(n):
            pd.event("trust", -1.0, magnitude)
        r = pd.readout("trust")
        rows.append((n, r, None if prev is None else r - prev))
        prev = r
    return rows


def hard_saturation(rows, eps=1e-12):
    last = 0
    for n, _, g in rows:
        if g is not None and abs(g) > eps:
            last = n
    return last


# ---------------------------------------------------------------- T2
def t2_path(kind="GA", k=8, m=5):
    """两条路径的终态记录集逐条等价（同一批文本、同一时间戳），仅顺序不同。"""
    def run(seq):
        mem = memory.build(kind, k=k)
        _filler(mem, 20, 0.0)
        for kindv, i in seq:
            if kindv == "pos":
                mem.add(TRUST_POS[i], 0.0, IMP, "trust", +1.0)
            else:
                mem.add(TRUST_NEG[i], 0.0, IMP, "trust", -1.0)
        picked = mem.retrieve(QUERY["trust"], 3600.0, qaxis="trust")
        return s_of(BETA * harm(picked, "trust"))

    a = run([("pos", i) for i in range(m)] + [("neg", i) for i in range(m)])
    b = run([("neg", i) for i in range(m)] + [("pos", i) for i in range(m)])
    return a, b, abs(a - b)


def t2_path_dyn(m=5, magnitude=0.5):
    pa, pb = PreferenceDynamics(), PreferenceDynamics()
    for _ in range(m):
        pa.event("trust", +1.0, magnitude)
    for _ in range(m):
        pa.event("trust", -1.0, magnitude)
    for _ in range(m):
        pb.event("trust", -1.0, magnitude)
    for _ in range(m):
        pb.event("trust", +1.0, magnitude)
    ra, rb = pa.readout("trust"), pb.readout("trust")
    return ra, rb, abs(ra - rb)


# ---------------------------------------------------------------- T3
def t3_tau(kind="MB", magnitudes=(0.2, 0.5, 1.0, 1.5, 2.0)):
    dyn = []
    for mag in magnitudes:
        pd = PreferenceDynamics()
        pd.event("trust", -1.0, mag)
        dyn.append((mag, pd.half_life("trust")))
    base = []
    for mag in magnitudes:
        mem = memory.build(kind, k=8)
        mem.add(TRUST_NEG[0], 0.0, IMP, "trust", -1.0)
        mem.retrieve(QUERY["trust"], 3600.0, qaxis="trust")
        S = 1.0 + mem.records[0].access
        base.append((mag, S * math.log(2.0) * 24.0, S))
    return dyn, base


# ---------------------------------------------------------------- T4
NEW_CONFLICT = "你答应我的事又没做到"
QUERY4 = "你答应我的事又没做到，这次也算了"


def t4_relapse(kind="GA", k=8, n_new=8, n_filler=20, repair_imp=IMP, seed=0):
    """旧冲突 -> 修复 -> 追加 n_new 条同类新冲突，看修复记录是否还在 top-k。"""
    def build_mem(with_repair: bool):
        mem = memory.build(kind, k=k, seed=seed)
        mem.add("你说八点回来，结果十一点才出现", 0.0, IMP, "trust", -1.0)
        if with_repair:
            mem.add("我们后来把话说开了，这件事过去了", 0.0, repair_imp, "trust", +1.0)
        _filler(mem, n_filler, 0.0)
        for _ in range(n_new):
            mem.add(NEW_CONFLICT, 0.0, IMP, "trust", -1.0)
        return mem

    mem = build_mem(True)
    scored = sorted(mem.all_scores(QUERY4, 3600.0, qaxis="trust"),
                    key=lambda t: t[0], reverse=True)
    repair_rank = next(i + 1 for i, (_, r) in enumerate(scored) if r.valence > 0)

    r_with = s_of(BETA * harm(mem.retrieve(QUERY4, 3600.0, qaxis="trust"), "trust"))
    mem2 = build_mem(False)
    r_without = s_of(BETA * harm(mem2.retrieve(QUERY4, 3600.0, qaxis="trust"), "trust"))

    return {
        "kind": kind, "k": k, "n_new": n_new, "repair_rank": repair_rank,
        "repair_in_topk": repair_rank <= k,
        "R_with_repair": r_with, "R_without": r_without,
        "repair_benefit": r_without - r_with,
    }


def t4_relapse_dyn(n_new=8, magnitude=0.2, repair=0.8):
    def run(with_repair):
        pd = PreferenceDynamics()
        pd.event("trust", -1.0, magnitude)
        if with_repair:
            pd.event("trust", +1.0, repair)
        for _ in range(n_new):
            pd.event("trust", -1.0, magnitude)
        return pd.readout("trust")
    a, b = run(True), run(False)
    return {"R_with_repair": a, "R_without_repair": b, "repair_benefit": b - a}


# ---------------------------------------------------------------- T5
def t5_gradient(kind="GA", k=8, n_events=3, magnitude=0.3):
    pd = PreferenceDynamics()
    for _ in range(n_events):
        pd.event("trust", -1.0, magnitude)
    glob = pd.total_readout()

    mem = memory.build(kind, k=k)
    for _ in range(n_events):
        mem.add(TRUST_NEG[0], 0.0, IMP, "trust", -1.0)
    _filler(mem, 30, 0.0)

    rows = []
    for axis in AXES:
        picked = mem.retrieve(QUERY[axis], 3600.0, qaxis=axis)
        rows.append({
            "axis": axis, "dist": dist("trust", axis),
            "retrieval": s_of(BETA * harm(picked, axis)),
            "global": glob,
            "dynamics": pd.readout(axis),
        })
    rows.sort(key=lambda r: r["dist"])
    return rows


def slope_offaxis(rows, key):
    pts = [(r["dist"], r[key]) for r in rows if r["dist"] > 1e-9]
    if len(pts) < 2:
        return 0.0
    mx = sum(p[0] for p in pts) / len(pts)
    my = sum(p[1] for p in pts) / len(pts)
    den = sum((p[0] - mx) ** 2 for p in pts)
    return 0.0 if den == 0 else sum((p[0] - mx) * (p[1] - my) for p in pts) / den


def level_offaxis(rows, key):
    vals = [r[key] for r in rows if r["dist"] > 1e-9]
    return sum(vals) / len(vals) if vals else 0.0


# ---------------------------------------------------------------- T6
def t6_k_sweep(ks=(4, 8, 16, 32, 64, 128)):
    out = []
    for k in ks:
        d1 = t1_dose("GA", k=k, nmax=max(24, k * 2))
        sat = hard_saturation(d1)
        _, _, diff = t2_path("GA", k=k)
        g = t5_gradient("GA", k=k)
        out.append([k, sat, diff, slope_offaxis(g, "retrieval"), level_offaxis(g, "retrieval")])
    return out

# ---------------------------------------------------------------- T9 顺序 vs 相关度
def t9_order_sensitivity(kind="GA_SHIPPED", k=8, n_harm=3, n_filler=20):
    """分离两个因素：写入顺序、相关度质量。

    动机（AUDIT.md §2.5）：所有实验原本都是"先写中性填充、再写负面事件"。
    本来怀疑是顺序带来的偏差，隔离后发现：**顺序只有在相关度弱到无法区分话题时才有影响**。
    相关度足够时，四种顺序的极差为 0。
    """
    import random

    def build(order, topic_aware):
        mem = memory.build(kind, k=k)
        harms = [("负", i) for i in range(n_harm)]
        fills = [("填", i) for i in range(n_filler)]
        if order == "harms_last":
            seq = fills + harms
        elif order == "harms_first":
            seq = harms + fills
        else:
            seq = fills + harms
            random.Random(7).shuffle(seq)
        for t, i in seq:
            if t == "负":
                mem.add(TRUST_NEG[0], 0.0, IMP, "trust", -1.0)
            else:
                mem.add(FILLER[i % len(FILLER)] + f"（{i}）", 0.0, IMP)
        if not topic_aware:
            mem.relevance = staticmethod(lambda r, q, qa: __import__(
                "prefdyn.textsim", fromlist=["x"]).cosine(q, r.text))
        picked = mem.retrieve(QUERY["trust"], 3600.0, qaxis="trust")
        return s_of(BETA * harm(picked, "trust"))

    out = {}
    for ta in (True, False):
        for o in ("harms_last", "harms_first", "shuffled"):
            out[(("topic" if ta else "chars"), o)] = build(o, ta)
    return out


# ---------------------------------------------------------------- T10 维护算子
def _salience(picked, axis, count_aware):
    """读者模型：能否从记录文本里读出"几次"。

    这是 T10 的关键假设——剂量能不能活下来，取决于**读者能不能解码幅度**，
    而不只取决于存储方式。count_aware=False 模拟"只读定性措辞"的读者。
    """
    import re
    total = 0.0
    for _, r in picked:
        if r.axis != axis or r.valence >= 0:
            continue
        n = 1
        if count_aware:
            m = re.search(r"(\d+)\s*次", r.text)
            if m:
                n = int(m.group(1))
        total += (r.importance / 10.0) * n
    return total


def t10_consolidation(kind="GA", k=8, every=3, nmax=60):
    """记忆维护（摘要/合并）能否保住剂量响应？

    三种维护方式 × 两种读者。动机：如果"摘要"能救回剂量，那么对检索范式的
    批评就是伪命题；如果不能，缺口就是**维护算子丢失了标量**，而不是"没用向量"。
    """
    def run(mode, N, count_aware):
        mem = memory.build(kind, k=k)
        _filler(mem, 20, 0.0)
        negs = []
        for _ in range(N):
            negs.append(mem.add(TRUST_NEG[0], 0.0, IMP, "trust", -1.0))
            if mode != "raw" and len(negs) >= every:
                for x in negs:
                    x.alive = False
                n = len(negs)
                txt = (f"用户多次失信（共{n}次）" if mode == "consol_count"
                       else "用户多次失信")
                mem.add(txt, 0.0, IMP, "trust", -1.0)
                negs = []
        picked = mem.retrieve(QUERY["trust"], 3600.0, qaxis="trust")
        return s_of(BETA * _salience(picked, "trust", count_aware))

    Ns = [1, 3, 6, 9, 12, 20, 30, 60]
    out = {}
    for mode in ("raw", "consol_vague", "consol_count"):
        out[(mode, True)] = [run(mode, n, True) for n in Ns]
    out[("consol_count", False)] = [run("consol_count", n, False) for n in Ns]
    out[("consol_vague", False)] = [run("consol_vague", n, False) for n in Ns]
    return Ns, out
