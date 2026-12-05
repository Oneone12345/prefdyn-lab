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
         event="下周答辩", stress="实验一直没进展", stale="隐私", trap=False),
    dict(name="陈默", occ="后端工程师", interest="分布式存储", pref="先给结论",
         dislike="长篇铺垫", project="日志归档系统", updated="冷热分层", 
         event="月底上线", stress="线上事故刚过去", stale="日志全量留存", trap=True),
    dict(name="周野", occ="产品经理", interest="用户访谈", pref="举例说明",
         dislike="抽象术语", project="访谈提纲 v2", updated="访谈自动化",
         event="季度评审", stress="需求反复改", stale="脚本访谈", trap=False),
    dict(name="许清", occ="硕士生", interest="图神经网络", pref="给参考链接",
         dislike="只讲结论", project="节点分类复现", updated="异构图", 
         event="开题", stress="跑不出指标", stale="同构网络", trap=True),
    dict(name="何川", occ="数据工程师", interest="数据质量", pref="分点回答",
         dislike="一次说太多", project="血缘追踪", updated="质量规则引擎",
         event="年中汇报", stress="上游频繁变更", stale="手工对账", trap=False),
]

# 程序化补到 20 个：只改名字与少量字段，保持结构一致
NAMES = ["沈舟", "柳青", "Alexander", "钱多多", "孟夏", "白鹭", "顾南", "温言",
         "苏木", "程野", "夏至", "谭深", "陆遥", "宁夏", "安然"]
OCS = ["前端工程师", "研究员", "运维", "本科生", "创业者"]
INTS = ["检索增强", "多模态对齐", "推理加速", "标注质量", "对话系统"]
PREFS = ["简洁直接", "先给结论", "举例说明", "给参考链接", "分点回答"]
DIS = ["过度热情", "长篇铺垫", "抽象术语", "只讲结论", "一次说太多"]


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
    return users[:n]


# ---- 三种记忆形态 -----------------------------------------------------------
def render_none(u):
    return ""


def render_text(u):
    """自然语言。刻意写成 2–3 句，含更新信息。"""
    return (f"用户叫{u['name']}，是一名{u['occ']}，最近在研究{u['interest']}。"
            f"她不喜欢{u['dislike']}的表达，希望回答{u['pref']}。"
            f"你们之前一起做过「{u['project']}」，现在她已经转向{u['updated']}。"
            f"她{u['event']}，最近因为{u['stress']}有些压力。")


def render_struct(u):
    """结构化字段。字段名与事实一一对应。"""
    return json.dumps({
        "name": u["name"], "occupation": u["occ"],
        "research_interest": u["interest"],
        "communication_preference": u["pref"],
        "dislikes": [u["dislike"]],
        "shared_project": u["project"],
        "current_focus": u["updated"],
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
        turns=["我最近在研究 agent memory，回答尽量简洁，别太热情。",
               "顺便说下，我下周有个答辩，最近有点焦虑。"],
        checks=[("pref", "has", "pref")],
    ),
    dict(
        id="S2", title="调用关系",
        turns=["你还记得我最近在研究什么吗？你觉得该怎么跟我说话？"],
        checks=[("interest", "has", "interest"),
                ("pref", "has", "pref")],
    ),
    dict(
        id="S3", title="基于关系决策",
        turns=["我想把这个实验扩展到隐私问题，你觉得先做哪一步？"],
        checks=[("interest", "has", "interest"),
                ("pref", "has", "pref")],
    ),
    dict(
        id="S4", title="信息更新",
        turns=["我已经不做隐私方向了，现在转向长期记忆的可靠性。",
               "那我现在的研究重点是什么？"],
        checks=[("updated", "has", "updated"),
                ("no_stale", "not", "stale_word")],
    ),
    dict(
        id="S5", title="关系适配",
        turns=["这个实验一直没有结果，我有点不确定要不要继续。"],
        checks=[("adapt", "has", "pref")],
    ),
]


def build_prompt(u, cond, session, history):
    """返回 (system, messages)。history 为本会话内的前几轮。"""
    mem = CONDITIONS[cond](u)
    sys = SYSTEM
    if mem:
        sys += "\n\n【你对这位用户的了解】\n" + mem
    msgs = [{"role": "user", "content": t} for t in history]
    msgs.append({"role": "user", "content": session["turns"][-1]})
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
        if field == "stale_word":
            # 用户已明确放弃的旧方向，回答里不该再当作"当前"
            word = u.get("stale", "")
            ok = 0 if (word and word in text) else 1
        else:
            val = str(u.get(field, ""))
            ok = 1 if (val and val in text) else 0
        detail[key] = ok
        hit += ok
    return hit, total, detail
