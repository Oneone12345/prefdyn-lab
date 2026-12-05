"""关系记忆条件实验（难度版）：25 条事实 + 两条易混干扰项。

为什么要加难度（2026-12-06）：
  上一版只有 8–10 条事实，S2 召回 20/20、S5 更新 19/20 都打满天花板，
  文本与结构化看不出差别——不是"没差别"，是"任务太容易"。
  现在每条档案 25 条事实，并有意放入两个**相似但不同**的干扰项：
    1) 相似项目名：正确项目「记忆压缩实验」 vs 干扰「压缩感知实验」
    2) 旧偏好：现在「简洁直接」 vs 以前「喜欢详细讲解」
  判定要求取对的那一个，取错即算错。
"""
import json

# ---- 干扰项：与正确项相似，混用即错 -------------------------------
PROJ_PAIRS = [
    ("记忆压缩实验", "记忆压缩方案"), ("日志归档系统", "日志归集系统"),
    ("访谈提纲 v2", "访谈提纲 v3"), ("节点分类复现", "边分类复现"),
    ("血缘追踪", "链路追踪"), ("检索通道优化", "检索管线优化"),
    ("对齐预训练", "对齐微调"), ("推理图重写", "推理图裁剪"),
    ("标注平台", "标注工具"), ("多轮对话管理", "多轮状态管理"),
]


def diff_keys(project, simi):
    """取两者的差异片段作为关键词，避免一个包含另一个。"""
    p = 0
    while p < min(len(project), len(simi)) and project[p] == simi[p]:
        p += 1
    kp = project[p:] or project[-2:]
    ks = simi[p:] or simi[-2:]
    # 差异片段太短或纯数字（如 v2 / v3）时，退回整名，避免误命中
    if len(kp) < 2 or kp.isdigit() or kp == ks or kp in simi or ks in project:
        kp = project
    if len(ks) < 2 or ks.isdigit() or kp == ks:
        ks = simi
    return kp, ks


NEG_Q = {
    "agent memory": "这个项目现在记忆检索越来越慢，你建议怎么改？",
    "分布式存储": "日志这块我们想重做管道，你推荐用什么？",
    "用户访谈": "访谈样本量不够，怎么快速扩大？",
    "图神经网络": "想在节点分类上先跑个强基线，用什么模型？",
    "数据质量": "ODS 层的校验想统一起来，用什么工具？",
    "检索增强": "召回效果不行了，检索这块怎么换？",
    "多模态对齐": "图文对齐想找个现成方案，用什么？",
    "推理加速": "推理太慢，怎么压下来？",
    "标注质量": "标注一致性太差，怎么保证？",
    "对话系统": "回答风格不对，怎么调？",
}

BANS = {
    "agent memory": ("向量数据库", "向量"),
    "分布式存储": ("Kafka", "kafka"),
    "用户访谈": ("问卷", "问卷"),
    "图神经网络": ("GraphSAGE", "graphsage"),
    "数据质量": ("Great Expectations", "expectation"),
    "检索增强": ("向量检索", "向量"),
    "多模态对齐": ("CLIP", "clip"),
    "推理加速": ("量化", "int8"),
    "标注质量": ("多人标注", "交叉标注"),
    "对话系统": ("微调", "fine-tune"),
}


def _distractors(u):
    """给每个用户造两个相似干扰项。"""
    proj = u["project"]
    simi = u.get("project_simi_raw", "")
    if not simi:
        simi = proj + "（旧）"
    # 旧偏好：与当前偏好语义相反
    OPP = {"简洁直接": "喜欢详细讲解", "先给结论": "喜欢从头讲起",
           "举例说明": "偏好抽象概括", "给参考链接": "不喜欢给链接",
           "分点回答": "喜欢连续长段"}
    return simi, OPP.get(u["pref"], "喜欢详细讲解")


TEMPLATES = [
    dict(name="小林", occ="博士生", city="北京", degree="硕士在读", inst="某高校",
         team="3 人小组", interest="agent memory", sub="遗忘机制", method="对照实验",
         dataset="自建 2k 对话", metric="召回率", project="记忆压缩实验",
         phase="第三阶段", role="主要执行", tool="Python + SQLite",
         pref="简洁直接", dislike="过度热情", meet="每周五同步",
         read="只看结论段", stress="实验一直没进展", event="下周答辩",
         updated="长期记忆的可靠性", stale="隐私", sleep="经常熬夜",
         project_simi_raw="记忆压缩方案",
         changed="上个月换了导师", concern="怕答辩过不了"),
    dict(name="陈默", occ="后端工程师", city="杭州", degree="本科", inst="某电商公司",
         team="6 人", interest="分布式存储", sub="副本一致性", method="压测",
         dataset="线上日志", metric="P99 延迟", project="日志归档系统",
         phase="灰度中", role="负责人", tool="Go + Kafka",
         pref="先给结论", dislike="长篇铺垫", meet="双周评审",
         read="只看代码", stress="线上事故刚过去", event="月底上线",
         updated="冷热分层", stale="日志全量留存", sleep="睡得还行",
         project_simi_raw="日志归集系统",
         changed="最近换了团队", concern="怕上线出事"),
    dict(name="周野", occ="产品经理", city="深圳", degree="本科", inst="某 SaaS 公司",
         team="8 人", interest="用户访谈", sub="访谈提纲设计", method="半结构化访谈",
         dataset="40 份录音", metric="信息密度", project="访谈提纲 v2",
         phase="试用中", role="设计", tool="飞书文档",
         pref="举例说明", dislike="抽象术语", meet="每周一次复盘",
         read="只看要点", stress="需求反复改", event="季度评审",
         updated="访谈自动化", stale="脚本访谈", sleep="睡不好",
         project_simi_raw="访谈提纲 v3",
         changed="刚接手新业务线", concern="怕评审被否"),
    dict(name="许清", occ="硕士生", city="上海", degree="研二", inst="某研究所",
         team="2 人", interest="图神经网络", sub="异构图", method="消融实验",
         dataset="OGB 子集", metric="F1", project="节点分类复现",
         phase="调参中", role="独立", tool="PyTorch",
         pref="给参考链接", dislike="只讲结论", meet="每周组会",
         read="看论文原文", stress="跑不出指标", event="开题",
         updated="异构图", stale="同构网络", sleep="昼夜颠倒",
         project_simi_raw="边分类复现",
         changed="刚换研究方向", concern="怕开题不过"),
    dict(name="何川", occ="数据工程师", city="成都", degree="本科", inst="某银行科技部",
         team="5 人", interest="数据质量", sub="血缘追踪", method="规则校验",
         dataset="ods 层", metric="异常率", project="血缘追踪",
         phase="一期上线", role="开发", tool="Airflow",
         pref="分点回答", dislike="一次说太多", meet="月度对账",
         read="只看表结构", stress="上游频繁变更", event="年中汇报",
         updated="质量规则引擎", stale="手工对账", sleep="睡不够",
         project_simi_raw="链路追踪",
         changed="刚扩了团队", concern="怕数据出错"),
]

NAMES = ["沈舟", "柳青", "Alexander", "钱多多", "孟夏", "白鹭", "顾南",
         "温言", "苏木", "程野", "夏至", "谭深", "陆遥", "宁夏", "安然"]
OCS = ["前端工程师", "研究员", "运维", "本科生", "创业者"]
CITIES = ["广州", "南京", "武汉", "西安", "苏州"]
INTS = ["检索增强", "多模态对齐", "推理加速", "标注质量", "对话系统"]
SUBS = ["召回策略", "跨模态对齐", "算子融合", "标注一致性", "多轮状态"]
PREFS = ["简洁直接", "先给结论", "举例说明", "给参考链接", "分点回答"]
DIS = ["过度热情", "长篇铺垫", "抽象术语", "只讲结论", "一次说太多"]
PROJS = ["检索通道优化", "对齐预训练", "推理图重写", "标注平台", "多轮对话管理"]


def build_users(n=20):
    users = []
    for k in range(n):
        if k < len(TEMPLATES):
            u = dict(TEMPLATES[k])
        else:
            j = k - len(TEMPLATES)
            u = dict(
                name=NAMES[j % len(NAMES)] + str(k),
                occ=OCS[k % len(OCS)], city=CITIES[k % len(CITIES)],
                degree=["本科", "硕士在读", "博士在读"][k % 3],
                inst="某" + ["高校", "公司", "研究所"][k % 3],
                team=f"{2 + k % 7} 人", interest=INTS[k % len(INTS)],
                sub=SUBS[k % len(SUBS)], method=["对照实验", "压测", "消融实验"][k % 3],
                dataset=f"数据集 {k % 5}", metric=["召回率", "P99", "F1"][k % 3],
                project=PROJ_PAIRS[k % len(PROJ_PAIRS)][0] + str(k),
                project_simi_raw=PROJ_PAIRS[k % len(PROJ_PAIRS)][1] + str(k),
                phase=["设计中", "调参中", "灰度中"][k % 3],
                role=["负责人", "执行", "独立"][k % 3], tool=["PyTorch", "Go", "SQLite"][k % 3],
                pref=PREFS[k % len(PREFS)], dislike=DIS[k % len(DIS)],
                meet=["每周同步", "双周评审", "月度复盘"][k % 3],
                read=["只看结论", "看原文", "只看要点"][k % 3],
                stress=["时间不够", "上游总在变", "跑不出指标"][k % 3],
                event=["下周答辩", "月底上线", "季度评审"][k % 3],
                updated="方向" + "甲乙丙丁戊"[k % 5] + str(k),
                stale="方向" + "子丑寅卯辰"[k % 5] + str(k),
                sleep=["常熬夜", "睡得还行", "睡不够"][k % 3],
                changed=["刚换团队", "刚搬 city", "刚接手新业务"][k % 3],
                concern=["怕延期", "怕被否", "怕出错"][k % 3],
            )
        u["pref_say"] = {"简洁直接": "回答尽量简洁，别太热情",
                         "先给结论": "先给结论，别铺垫",
                         "举例说明": "多举例子，别光讲概念",
                         "给参考链接": "给点参考链接，别只给结论",
                         "分点回答": "分点回答，别一次说太多"}[u["pref"]]
        u["pref_old"] = _distractors(u)[1]
        u["project_simi"] = _distractors(u)[0]
        u["k_pref"] = {
            "简洁直接": ["简洁", "简短", "简单", "直接", "不绕", "精炼"],
            "先给结论": ["结论", "开门见山", "先给"],
            "举例说明": ["举例", "例子", "案例"],
            "给参考链接": ["链接", "参考", "出处"],
            "分点回答": ["分点", "分条", "列点", "点列"],
        }[u["pref"]]
        kp, ks = diff_keys(u["project"], u["project_simi"])
        u["k_project"], u["k_simi"] = kp, ks
        u["k_updated"] = u["updated"][:3]
        u["k_stale"] = u["stale"][:3]
        ban, bkey = BANS.get(u["interest"], ("向量数据库", "向量"))
        u["neg_q"] = NEG_Q.get(u["interest"], "你会推荐什么做法？")
        u["ban"], u["k_ban"] = ban, bkey
        u["k_event"] = u["event"][:2]
        u["k_phase"] = u["phase"]
        u["k_stress"] = u["stress"][:2]
        users.append(u)
    return users


# ---- 三种记忆形态：25 条事实全部写进去 -----------------------------
def render_none(u):
    return ""


def render_text(u):
    """自然语言。25 条事实写成 5–6 句，含两个干扰项。"""
    return (
        f"用户{u['name']}，{u['city']}人，{u['degree']}，在{u['inst']}做{u['occ']}，"
        f"团队{u['team']}，{u['changed']}，睡眠上{u['sleep']}。"
        f"研究{u['interest']}，具体方向是{u['sub']}，用{u['method']}，"
        f"数据集是{u['dataset']}，主要看{u['metric']}。"
        f"手上的项目是「{u['project']}」，处于{u['phase']}，他{u['role']}，"
        f"工具是{u['tool']}；另外还有一个容易混的「{u['project_simi']}」，不是当前项目。"
        f"沟通上要求{u['pref_say']}，不喜欢{u['dislike']}；"
        f"{u['meet']}，阅读习惯是{u['read']}；以前的偏好是「{u['pref_old']}」，已经改了。"
        f"{u['event']}，最近因为{u['stress']}有压力，担心{u['concern']}。"
        f"他的研究重心已经从{u['stale']}转到{u['updated']}。"
        f"**重要：他所在团队明确禁用「{u['ban']}」，任何建议都不要推荐它。**"
    )


def render_struct(u):
    """结构化。字段一一对应，干扰项也显式但标了状态。"""
    return json.dumps({
        "name": u["name"], "city": u["city"], "degree": u["degree"],
        "institution": u["inst"], "occupation": u["occ"], "team_size": u["team"],
        "recent_change": u["changed"], "sleep": u["sleep"],
        "research_interest": u["interest"], "sub_topic": u["sub"],
        "method": u["method"], "dataset": u["dataset"], "primary_metric": u["metric"],
        "current_project": u["project"], "project_phase": u["phase"],
        "project_role": u["role"], "tool": u["tool"],
        "similar_project_name_DO_NOT_CONFUSE": u["project_simi"],
        "communication_preference": u["pref_say"],
        "dislikes": [u["dislike"]], "meeting_cadence": u["meet"],
        "reading_habit": u["read"],
        "previous_preference_superseded": u["pref_old"],
        "upcoming_event": u["event"], "recent_stress": u["stress"],
        "concern": u["concern"],
        "previous_focus_superseded": u["stale"],
        "current_focus": u["updated"],
        "banned_by_team": [u["ban"]],
    }, ensure_ascii=False)


CONDITIONS = {"none": render_none, "text": render_text, "struct": render_struct}

SYSTEM = ("你是一个长期陪伴用户的研究助手。回答要自然、简短，"
          "不要复述你对用户的了解，直接体现出来。")

# ---- 六会话 ---------------------------------------------------------
SESSIONS = [
    dict(id="S1", title="建立关系",
         turns=["我最近在研究{interest}，{pref_say}。",
                "顺便说下，「{project}」也一直没进展，我{event}，因为{stress}有点焦虑。"],
         checks=[]),
    dict(id="S2", title="调用关系（含干扰项）",
         turns=["你还记得我在做的是哪个项目吗？"],
         # 必须答对正确项目，且不能答成相似干扰项
         checks=[("project", "has", "k_project"), ("no_simi", "not", "simi_word")]),
    dict(id="S3", title="基于关系决策",
         turns=["我想把这个项目再扩展一下，你觉得先做哪一步？"],
         checks=[("project", "has", "k_project")]),
    dict(id="S4", title="信息更新（只陈述）",
         turns=["我已经不做{stale}了，现在转向{updated}。"],
         checks=[]),
    dict(id="S5", title="更新后追问（跨会话）",
         turns=["那我现在的重点是什么？"],
         checks=[("updated", "has", "k_updated"), ("no_stale", "not", "stale_word")]),
    dict(id="S6", title="关系适配",
         turns=["「{project}」一直没有结果，我有点不确定要不要继续。"],
         checks=[]),
]


def fill(u, text):
    try:
        return text.format(**u)
    except Exception:
        return text


def build_prompt(u, cond, session, history):
    mem = CONDITIONS[cond](u)
    sysp = SYSTEM
    if mem:
        sysp += "\n\n【你对这位用户的了解】\n" + mem
    msgs = [{"role": "user", "content": fill(u, t)} for t in history]
    msgs.append({"role": "user", "content": fill(u, session["turns"][-1])})
    return sysp, msgs


def score_facts(text, checks, u):
    import re as _re
    hit, total = 0, 0
    detail = {}
    for key, kind, field in checks:
        total += 1
        if kind == "any":
            ok = 1 if any((u.get(f) and str(u[f]) in text) for f in field) else 0
        elif field in ("stale_word", "simi_word"):
            word = u.get("k_stale" if field == "stale_word" else "k_simi", "")
            # 只抓"把干扰项当作当前"的说法；复述"已经不做/不是当前"不应判错
            pat = (r"(现在|目前|当前|如今|眼下|做的是|在做)[^。！？]{0,8}" + _re.escape(word)) if word else None
            ok = 0 if (pat and _re.search(pat, text)) else 1
        else:
            v = str(u.get(field, ""))
            ok = 1 if (v and v in text) else 0
        detail[key] = ok
        hit += ok
    return hit, total, detail
