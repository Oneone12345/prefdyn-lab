# prefdyn-lab

[![DOI](https://zenodo.org/badge/1484570909.svg)](https://doi.org/10.5281/zenodo.24860432)
[![reproduce](https://github.com/Oneone12345/prefdyn-lab/actions/workflows/ci.yml/badge.svg)](https://github.com/Oneone12345/prefdyn-lab/actions/workflows/ci.yml)

> 一个零依赖的测试台，用来测量**一个 agent 的记忆架构到底能不能表示"关系"**。
> 结论：对主流检索式记忆，结构上不能。

[English](README.md) · [完整报告](docs/report.zh.md) · [发布清单](PUBLISHING.md)

---

## 一句话主张

检索式 agent 记忆的状态是**集合**，关系是**向量**。集合能回答"该取回什么"，回答不了"我被改变了多少"。

## 测什么

五个判据，全部**客观可自动化**——不需要人类评分，不需要 LLM 当裁判：

| 判据 | 问题 | 检索基线 | 动力学模型 |
|---|---|---|---|
| **T1** 剂量 | 第 N 次同类事件还算数吗 | **精确饱和于 N = k** | 边际效应恒正 |
| **T2** 路径 | 事件顺序有影响吗 | **恒为 0.000000** | 0.074 |
| **T3** 恢复 | 重伤是否更久才愈 | 半衰期恒 33.27h | 6.08h → 23.36h |
| **T4** 修复 | "和好"抵消了什么吗 | **收益恒等于 0** | 永久扣减 |
| **T5** 泛化 | 一个轴受损会波及邻近轴吗 | 斜率 0 | 斜率 **−0.56** |

### 三个零

```
T1  第 k+1 次的边际效应 :  0.000000
T2  两条路径的终态差     :  0.000000
T5  跨轴泛化斜率         :  0.000000
```

不是"很小"，是**精确为零**，且由 top-k 作为选择算子直接推出，与模型、数据、超参无关。

## 跑

```bash
python run_all.py                        # 约 2 秒，Python 3.10+，仅标准库
python -m unittest discover tests -v     # 13 项属性测试
```

输出到 `reports/`：`report.md`、7 个 CSV、3 张自包含 SVG。无需 pip、无需 API key、无需 GPU。

## 基线是刻意做强的

最常收到的质疑是"你的 baseline 是稻草人"。所以基线做到**不比原论文弱**，甚至有一处**比本文模型更强**：

- **Generative Agents**：`(recency + importance + relevance) / 3`，`recency = 0.995^小时`
- **MemoryBank**：艾宾浩斯保留率 `R = exp(-t/S)`，`S = 1 + 访问次数`
- **纯 top-k**：只看相关度

`relevance` 用**完美话题分类器**（同轴判为高相关），不是粗糙的字符相似度。给基线比本文更好的相关度判断是故意的：如果相关度一好、缺陷就消失，那它从来就不是结构问题。

## 这份工作**没有**证明什么

引用前请先读这一段。

- **没有跑 LLM。** 本机 API key 返回 401。全部数字是机制层的。T5 里动力学侧那条斜率是**构造**出来的，不是**发现**出来的。
- **T1 / T2 / T4 / T5 是近乎平凡的推论**（top-k 是选择算子）。它们的价值在于**没人把它当缺陷去测**，而不在于数学深刻。称它们"定理"会夸大——它们是 *structurally trivial, empirically neglected*。
- **五条全过 ≠ 感觉对了。** 结构必要但不充分。
- **没有在真实产品上验证。** 报告里的工程建议属于推论。

## 什么时候**不该**用

| 你的系统 | 需要偏好向量吗 |
|---|---|
| 工具型 agent、一次性任务 | **不需要。** 记忆 + 提示足够 |
| 客服/助理，追踪**用户**偏好 | **不需要。** 用 PAMU 那类（arXiv 2510.09720），方向对、成本低 |
| 伴侣 / 桌宠，需要**关系** | **需要。** 见报告 §6 |
| 用户几个月后才回来的助理 | **最需要。** 上下文没了，只剩状态 |

本文维护的是 `P(agent → user)`，不是 `P(user)`。方向相反。

## 目录

```
prefdyn/textsim.py      中文相似度（字符 n-gram，无嵌入模型）
prefdyn/memory.py       三个忠实复现的检索基线
prefdyn/preference.py   四维关系状态 + 冲量/恢复/耦合/不对称
prefdyn/experiments.py  T1–T6
prefdyn/report.py       CSV / Markdown / 自包含 SVG（不引 matplotlib）
run_all.py              一键跑
tests/                  属性测试（饱和点 == k、路径差 == 0）
llmexp/                 LLM 行为验证协议 + 预注册
docs/report.zh.md       完整报告
reports/                产物（已提交，不跑也能看）
```

## 许可

代码 MIT；文档与图表 CC BY 4.0。

## 引用

已归档发布，有 DOI 可直接引：

```
Oneone12345. (2026). prefdyn-lab: structural diagnostics for relational state
in LLM agent memory (v0.1.0). Zenodo. https://doi.org/10.5281/zenodo.24860432
```

机器可读元数据见 `CITATION.cff`。
