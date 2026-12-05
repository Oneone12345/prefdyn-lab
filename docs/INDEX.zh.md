# 文档地图

最后更新 2026-12-06

**这个项目写了一年量级的文档量，但不是每份都还代表现状。** 下表标了状态，
先看"现行"，历史文档只在想追溯"当时怎么想的"时读。

---

## 现行（代表当前结论）

| 文档 | 是什么 | 为什么现在读它 |
|---|---|---|
| **`FINAL_KIT_AND_LESSONS.zh.md`** | **交付文档** | 测量套件 + 三类量具假象 + 九条检查清单。**只读这一份也可以** |
| `ONE_PAGE_CONCLUSION.zh.md` | 一页结论 | 全部条件对比表（无/文本/结构化/自产/长历史）+ 五条发现 |
| `LITERATURE_COVERAGE.zh.md` | 文献覆盖清单 | 谁已经做过什么 + "不要重复做"九条 |
| `MEM_CONDITION_DESIGN.zh.md` | 记忆条件实验设计 | 三形态设计 + 四个必须先填的坑 |
| `P1_VALIDATION_FAILURE.zh.md` | 外部验证失败记录 | 为什么"评判者"这条路最后指向 rubric 本身 |
| `report.zh.md` | 机制层完整报告 | T1–T6 的推导与图表，**唯一不依赖 API 的部分** |

## 历史（记录过程，勿引结论）

| 文档 | 时期 | 备注 |
|---|---|---|
| `research-program.zh.md` | P0 纲领 | Q1/Q2 框架仍有效；状态行已更新为"P1 已证伪" |
| `context-dynamics-design.zh.md` | 初版设计 | 顶部有横幅：已被执行取代 |
| `EXPERIMENT_PROTOCOL.zh.md` | P1 协议 | 词法口径，已废弃；闸门设计仍沿用 |
| `P1_RESULTS.zh.md` | P1 第一轮 | 顶部有警示：warmth 实为归责，不得作"变冷"引用 |
| `MEM_RESULTS_R1.zh.md` | 记忆条件第一轮 | 两个会话无效（答案在题干里） |
| `MEM_RESULTS_R2.zh.md` | 修正后 | 写回是关键：1/20 → 19/20 |
| `MEM_RESULTS_R3_self.zh.md` | 自产式 | 顶部有撤回：两条结论已翻 |
| `MEM_RESULTS_R4_correction.zh.md` | 撤回与修正 | 项目名 0/20 其实"没告诉过它" |
| `MEM_RESULTS_R5_hard.zh.md` | 25 事实 + 干扰项 | 难度没起作用；结构化贵 2.3× |
| `MEM_RESULTS_R6_S3_semantic.zh.md` | S3 语义重判 | 字面 10 vs 3 是假差 |
| `MEM_RESULTS_R7_tasks.zh.md` | 三道硬题 | "任务类型决定编码"是量具假象 |
| `MEM_RESULTS_R8_self_tasks.zh.md` | 自产 × 硬题 | 67 字 ≈ 288 字 |

## 已被取代

| 文档 | 取代者 | 原因 |
|---|---|---|
| `P2_RESEARCH_PLAN.zh.md` | `MEM_CONDITION_DESIGN.zh.md` + 独立仓库 `relstate-lab` | 原计划测累积/修复/顺序；实际先做了"记忆能否被用上" |

---

## 阅读路径建议

**只想知道结论** → `ONE_PAGE_CONCLUSION.zh.md`

**想复用测量方法** → `FINAL_KIT_AND_LESSONS.zh.md` 第一部分 + 九条清单

**想知道这个项目踩过什么坑** → `FINAL_KIT_AND_LESSONS.zh.md` 第二部分

**想接着往下做** → `LITERATURE_COVERAGE.zh.md` 的"不要重复做"，再去 `relstate-lab`

**想核对数字** → `reports/` 下的 CSV（每条含原文）+ `*_manifest.json`（含 commit 与模型）

---

## 一句话提醒

> 本项目有 **5 次**把量具假象当成发现的经历，其中 3 次如果少做一步核对就会写进报告。
> 所有历史文档顶部都加了横幅——**看到横幅就说明那段文字已被后续结果修正。**
