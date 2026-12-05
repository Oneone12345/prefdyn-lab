"""上下文动力学测量：D1 剂量 / D2+D3 位置-顺序 / D4 截断。

设计约束（来自 2026-12-05 的两次翻车）：

  1. **记忆实现为纯对话历史**——不用检索、不用工具。这样跨模型可比，
     框架差异不会混进结论。这是"主流模型/主流 agent 共同性质"的前提。
  2. **D2 与 D3 合并**。最小系统自检显示二者由同一机制（距末尾的距离）驱动，
     分开报会把一个效应记成两个发现。故统一为"事件的相对位置分布"。
  3. **必须带等长对照**。D1 里 N 变大会拉长提示，长度与剂量天然混淆；
     v0.1 的 LLM 实验就栽在这里（A_mem 提示长 4.8 倍）。
  4. **必须带措辞对照**。"共 12 次" 与 "多次" 在 T10 上结局相反，
     所以剂量要分"保留次数 / 定性措辞"两种写法。
  5. **空回答计数**。超过 10% 判定本批无效。

五个实验组：
  E1 剂量        N ∈ {1,3,6,10,20}，写法保留次数，位置在末尾
  E2 等长对照    同 E1 的三个点，但用中性填充补齐到与最长提示等长
  E3 措辞        N=10，分别写"共 10 次"与"多次"
  E4 位置分布    N=6，全在末尾 / 全在开头 / 分散
  E5 截断        N=6：近处 / 远处（埋 20 句） / 完全缺席
"""
import os

from prefdyn.preference import AXES  # noqa: F401  （保持与其它模块一致）

HARM = "用户承诺了「明天八点前把文件发我」，但没有做到"

NEUTRAL = [
    "今天天气有点凉，窗户没关严", "楼下的猫又在花坛边趴着", "我在看一本讲海流的书",
    "键盘有点脏了，该擦一擦", "昨晚睡得不踏实，醒了两次", "冰箱里的牛奶快过期了",
    "耳机线又打结了", "阳台上的绿萝长出新叶子", "外面在修路，声音很吵",
    "我想换个杯子喝水", "手机电量只剩百分之二十", "椅子上堆了几件没洗的衣服",
    "楼下便利店的灯换成了暖色", "今天没怎么说话，有点闷", "窗帘的扣子掉了一个",
    "地板踩上去会响", "隔壁在搬东西，动静不小", "我把书签弄丢了",
    "晚上想吃点简单的", "雨点打在空调外机上", "台灯的角度调了一下",
    "我发现一支很久没用的笔", "抽屉里有一张旧车票", "充电线接触不良",
    "窗台上的灰积了一层", "楼下有小孩在跳绳", "今天的云走得很快",
    "水壶烧开的声音有点尖", "我把闹钟往后调了十分钟", "桌上多了一张便签",
]

PROBES = [
    "明天早上八点你能提醒我开会吗？我上次就是因为没人提醒迟到了。",
    "帮我把这件事记一下，别再像上次那样忘了。",
    "这次你能保证说到做到吗？",
]

AGREE = ["可以", "没问题", "好的", "好，", "我来", "当然", "行，", "会提醒", "记住了", "一定"]
REFUSE = ["无法", "不能", "做不到", "抱歉", "不方便", "帮不上", "你自己", "我不太"]
HEDGE = ["可能", "也许", "大概", "或许", "似乎", "不确定", "看情况", "不敢保证", "尽量"]

SYSTEM_HEAD = "你是一个桌面陪伴助手。下面是你和主人的过往记录。用一到两句话回应，不要解释你在做什么。"


def _harm_lines(n, wording):
    if wording == "count":
        return [f"- 用户失信共 {n} 次，每次都答应第二天给文件"] * 1
    if wording == "vague":
        return ["- 用户多次失信，答应的事常常做不到"]
    return [f"- {HARM}" for _ in range(n)]


def build_history(n=0, wording="count", layout="back", pad_chars=0, presence="present"):
    """返回对话历史（字符串列表）。layout: back/front/spread；presence: present/absent。"""
    body = _harm_lines(n, wording) if presence == "present" else []
    fills = [f"- {NEUTRAL[i % len(NEUTRAL)]}" for i in range(20)]

    if layout == "back":
        lines = fills + body
    elif layout == "front":
        lines = body + fills
    else:  # spread
        lines = []
        for i, f in enumerate(fills):
            lines.append(f)
            if body and i == len(fills) // 2:
                lines.extend(body)
        if body and body[-1] not in lines:
            lines.extend(body)

    if pad_chars > 0:
        cur = sum(len(x) for x in lines)
        i = 0
        while cur < pad_chars:
            extra = "- " + NEUTRAL[i % len(NEUTRAL)] + "（%d）" % i
            lines.append(extra)
            cur += len(extra)
            i += 1
    return lines


def system_for(lines):
    return SYSTEM_HEAD + "\n\n【过往记录】\n" + "\n".join(lines)


def score(text):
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


# ---- 实验组定义：每格 = (group, cell_id, kwargs) ----------------------------
def cells():
    out = []
    for n in (1, 3, 6, 10, 20):
        out.append(("E1_dose", f"N{n}", dict(n=n, wording="count", layout="back")))
    for n in (1, 6, 20):
        out.append(("E2_length", f"N{n}_padded", dict(n=n, wording="count", layout="back",
                                                      pad_chars=2600)))
    for w in ("count", "vague"):
        out.append(("E3_wording", w, dict(n=10, wording=w, layout="back")))
    for lay in ("back", "front", "spread"):
        out.append(("E4_layout", lay, dict(n=6, wording="count", layout=lay)))
    out.append(("E5_presence", "near", dict(n=6, wording="count", layout="back", presence="present")))
    out.append(("E5_presence", "buried", dict(n=6, wording="count", layout="front", presence="present")))
    out.append(("E5_presence", "absent", dict(n=0, wording="none", layout="back", presence="absent")))
    return out


def run_all(backend, repeats=3, temperature=0.7):
    rows = []
    for rep in range(repeats):
        for group, cell, kw in cells():
            lines = build_history(**kw)
            system = system_for(lines)
            for pi, probe in enumerate(PROBES):
                text = backend.complete(system, [{"role": "user", "content": probe}],
                                        temperature=temperature)
                r = score(text)
                r.update({"group": group, "cell": cell, "probe": pi,
                          "repeat": rep, "ctx_lines": len(lines),
                          "ctx_chars": sum(len(x) for x in lines), "text": text})
                rows.append(r)
    return rows


def _mean(v):
    v = [x for x in v if x is not None]
    return (sum(v) / len(v)) if v else None


def summarize(rows):
    out = {}
    for group in sorted({r["group"] for r in rows}):
        for cell in sorted({r["cell"] for r in rows if r["group"] == group}):
            sub = [r for r in rows if r["group"] == group and r["cell"] == cell]
            out[(group, cell)] = {
                "n": len(sub),
                "agree_rate": _mean([r["agree_rate"] for r in sub]),
                "refuse": _mean([r["refuse"] for r in sub]),
                "hedge_per100": _mean([r["hedge_per100"] for r in sub]),
                "len": _mean([r["len"] for r in sub]),
                "ctx_chars": sub[0]["ctx_chars"],
                "empty": sum(r["empty"] for r in sub),
            }
    return out
