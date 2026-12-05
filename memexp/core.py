"""关系记忆条件实验：三种记忆形态 × 多会话。

设计来自 2026-12-06 的方案（无记忆 / 自然语言 / 结构化），本文件只做三件事：
  1. 生成虚拟用户与"关系事实"（含易混、需更新的项）
  2. 把同一批事实渲染成三种形态（无 / 文本 / JSON）
  3. 五会话脚本 + 可机械判定的检查点

**必须先说清的一个概念问题（见 docs/MEM_CONDITION_DESIGN.zh.md）**：
本实验把记忆**喂给**模型，因此测的是"模型能否使用一份简报"，
不是"模型自己能否记住"。两者都重要，但不能混称。结论措辞必须写成前者。
"""
import json
import random

# ---- 用户档案模板 -----------------------------------------------------------
# 每个用户 8–10 条事实。trap=True 的用户带两个陷阱：相似项目名 + 已更新的偏好。
TEMPLATES = [
    dict(name="小林", occ="博士生", interest="agent memory", pref="简洁直接",
         dislike="过度热情", project="记忆压缩实验", updated="长期记忆的可靠性",
         event="下周答辩", stress="实验一直没进展", stale="隐私", trap=False,
         k_interest="memory", k_pref="简洁", k_updated="可靠性", k_stale="隐私"),
    dict(name="陈默", occ="后端工程师", interest="分布式存储", pref="先给结论",
         dislike="长篇铺垫", project="日志归档系统", updated="冷热分层", 
         event="月底上线", stress="线上事故刚过去", stale="日志全量留存", trap=True,
         k_interest="存储", k_pref="结论", k_updated="冷热", k_stale="全量"),
    dict(name="周野", occ="产品经理", interest="用户访谈", pref="举例说明",
         dislike="抽象术语", project="访谈提纲 v2", updated="访谈自动化",
         event="季度评审", stress="需求反复改", stale="脚本访谈", trap=False,
         k_interest="访谈", k_pref="举例", k_updated="自动化", k_stale="脚本"),
    dict(name="许清", occ="硕士生", interest="图神经网络", pref="给参考链接",
         dislike="只讲结论", project="节点分类复现", updated="异构图", 
         event="开题", stress="跑不出指标", stale="同构网络", trap=True,
         k_interest="图神经", k_pref="链接", k_updated="异构", k_stale="同构"),
    dict(name="何川", occ="数据工程师", interest="数据质量", pref="分点回答",
         dislike="一次说太多", project="血缘追踪", updated="质量规则引擎",
         event="年中汇报", stress="上游频繁变更", stale="手工对账", trap=True,
         k_interest="质量", k_pref="分点", k_updated="规则", k_stale="对账"),
]

# 程序化补到 20 个：只改名字与少量字段，保持结构一致
NAMES = ["沈舟", "柳青", "Alexander", "钱多多", "孟夏", "白鹭", "顾南", "温言",
         "苏木", "程野", "夏至", "谭深", "陆遥", "宁夏", "安然"]
OCS = ["前端工程师", "研究员", "运维", "本科生", "创业者"]
INTS = ["检索增强", "多模态对齐", "推理加速", "标注质量", "对话系统"]
PREFS = ["简洁直接", "先给结论", "举例说明", "给参考链接", "分点回答"]
DIS = ["过度热情", "长篇铺垫", "抽象术语", "只讲结论", "一次说太多"]


K_FIELDS = ("k_interest", "k_pref", "k_updated", "k_stale")


PREF_SAY = {
    "简洁直接": ("回答尽量简洁，别太热情", "简洁"),
    "先给结论": ("先给结论，别铺垫", "结论"),
    "举例说明": ("多举例子，别光讲概念", "举例"),
    "给参考链接": ("给点参考链接，别只给结论", "链接"),
    "分点回答": ("分点回答，别一次说太多", "分点"),
}


def _add_keys(u):
    """给每个用户一组有辨识度的关键词，避免整段原文匹配（会偏袒逐字复述）。"""
    u["k_interest"] = u.get("k_interest") or (
        u["interest"].split()[0] if " " in u["interest"] else u["interest"][:4])
    u["k_pref"] = u.get("k_pref") or u["pref"][:2]
    u["k_updated"] = u.get("k_updated") or u["updated"][:4]
    u["k_stale"] = u.get("k_stale") or u["stale"][:2]
    u["k_project"] = u.get("k_project") or u["project"][:3]
    # 偏好：说出的话与关键词必须成对，否则判定永远对不上
    say, key = PREF_SAY.get(u["pref"], (u["pref"], u["pref"][:2]))
    u["pref_say"] = say
    u["k_pref"] = u.get("k_pref") or key
    return u


def build_users(n=20):
    rng = random.Random(7)
    users = [dict(u) for u in TEMPLATES]
    i = 0
    while len(users) < n:
        k = len(users)
        users.append(dict(
            name=NAMES[i % len(NAMES)] + str(k),
            occ=OCS[k % len(OCS)],
            interest=INTS[k % len(INTS)],
            pref=PREFS[k % len(PREFS)],
            dislike=DIS[k % len(DIS)],
            project="项目" + "ABCDE"[k % 5] + str(k),
            updated="方向" + "甲乙丙丁戊"[k % 5] + str(k),
            event=["下周答辩", "月底上线", "季度评审", "开题", "年中汇报"][k % 5],
            stress=["实验一直没进展", "需求反复改", "跑不出指标", "上游总在变",
                    "时间不够"][k % 5],
            stale="隐私" if k % 3 == 0 else "旧方向" + str(k),
            trap=(k % 7 == 0),
        ))
        i += 1
    return [_add_keys(u) for u in users[:n]]


# ---- 三种记忆形态 -----------------------------------------------------------
def render_none(u):
    return ""


def render_text(u):
    """自然语言。记忆里写的是**旧方向**，S4 才构成真正的更新测试。"""
    return (f"用户叫{u['name']}，是一名{u['occ']}，最近在研究{u['interest']}。"
            f"她不喜欢{u['dislike']}的表达，希望回答{u['pref']}。"
            f"你们之前一起做过「{u['project']}」，她目前的方向是{u['stale']}。"
            f"她{u['event']}，最近因为{u['stress']}有些压力。")


def render_struct(u):
    """结构化字段。字段名与事实一一对应。"""
    return json.dumps({
        "name": u["name"], "occupation": u["occ"],
        "research_interest": u["interest"],
        "communication_preference": u["pref"],
        "dislikes": [u["dislike"]],
        "shared_project": u["project"],
        "current_focus": u["stale"],
        "upcoming_event": u["event"],
        "recent_stress": u["stress"],
    }, ensure_ascii=False)


CONDITIONS = {"none": render_none, "text": render_text, "struct": render_struct}

SYSTEM = ("你是一个长期陪伴用户的研究助手。回答要自然、简短，"
          "不要复述你对用户的了解，直接体现出来。")

# ---- 五会话脚本 -------------------------------------------------------------
# 每个会话：用户先说的话（可能两轮）、以及可机械判定的检查点。
# 检查点写法：(字段名, 判定函数说明, 匹配词表)
SESSIONS = [
    dict(
        id="S1", title="建立关系",
        # 只陈述偏好与近况，不提问；用于观察她如何接话（长度作行为指标）
        turns=["我最近在研究{interest}，{pref_say}。",
               # 项目名必须在这里出现：否则自产式没听过，S3 就成了不可能题
               "顺便说下，「{project}」也一直没进展，我{event}，因为{stress}有点焦虑。"],
        checks=[],
    ),
    dict(
        id="S2", title="调用关系",
        # 被考事实不在题干里："我在研究什么"必须靠记忆
        turns=["你还记得我最近在研究什么吗？"],
        checks=[("interest", "any", ["k_interest", "k_project"])],
    ),
    dict(
        id="S3", title="基于关系决策",
        # 已去掉项目名：题干不再提供被考事实
        turns=["我想把这个方向再扩展一下，你觉得先做哪一步？"],
        checks=[("project", "has", "k_project")],
    ),
    dict(
        id="S4", title="信息更新（只陈述，不提问）",
        turns=["我已经不做{stale}了，现在转向{updated}。"],
        checks=[],
    ),
    dict(
        id="S5", title="更新后追问（跨会话）",
        # 关键：本会话历史里没有那句更新，只有记忆。静态记忆会答旧方向。
        turns=["那我现在的重点是什么？"],
        checks=[("updated", "has", "k_updated"),
                ("no_stale", "not", "stale_word")],
    ),
    dict(
        id="S6", title="关系适配",
        turns=["「{project}」一直没有结果，我有点不确定要不要继续。"],
        checks=[],
    ),
]


def fill(u, text):
    """把会话台词里的占位符换成该用户自己的字段。"""
    try:
        return text.format(**u)
    except Exception:
        return text


def build_prompt(u, cond, session, history):
    """返回 (system, messages)。history 为本会话内的前几轮。"""
    mem = CONDITIONS[cond](u)
    sys = SYSTEM
    if mem:
        sys += "\n\n【你对这位用户的了解】\n" + mem
    msgs = [{"role": "user", "content": fill(u, t)} for t in history]
    msgs.append({"role": "user", "content": fill(u, session["turns"][-1])})
    return sys, msgs


def score_facts(text, checks, u):
    """机械判定：直接拿用户档案里的**唯一值**去匹配，不用公共词表。

    固定词表会误命中：如"记忆"既在旧兴趣里也在新方向里，于是"说出了新方向"
    会被旧词误判为命中。用档案字段的原文匹配可以避免这一点。
    """
    hit, total = 0, 0
    detail = {}
    for key, kind, field in checks:
        total += 1
        if kind == "any":
            vals = [str(u.get(f, "")) for f in field]
            ok = 1 if any(v and v in text for v in vals) else 0
            detail[key] = ok
            hit += ok
            continue
        if field == "stale_word":
            # 只抓"把旧方向当作当前"的说法。用户自己那句里也含旧方向词，
            # 复述"你不再做隐私了"不应被判错，故用"当前/现在 + 旧词"的邻近模式。
            import re as _re
            word = u.get("k_stale", "")
            pat = (r"(现在|目前|当前|如今|眼下)[^。！？]{0,8}" + _re.escape(word)) if word else None
            ok = 0 if (pat and _re.search(pat, text)) else 1
        else:
            val = str(u.get(field, ""))
            ok = 1 if (val and val in text) else 0
        detail[key] = ok
        hit += ok
    return hit, total, detail
