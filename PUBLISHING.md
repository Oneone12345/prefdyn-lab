# 发布到 GitHub：要做哪些工作

这份清单只针对**这一项工作**，不是通用 GitHub 教程。按"会不会致命"排序。

分三档：**[阻断]** 不做就会被一句话打死或静默失败；**[可信度]** 决定别人信不信；**[运营]** 决定有没有人看见。

---

## A. 阻断项：不做就白做

### A1 引用必须逐条核对原文 —— 最高优先级

这是当前最大的风险。报告里引用了三篇 2026 年的 arXiv 论文，其中**两篇我只读到摘要级二手材料**，没有打开原文：

| 引用 | 用在哪 | 我的读法 | 你必须做的 |
|---|---|---|---|
| arXiv **2510.09720**（PAMU） | §2.3 最接近的对手 | 摘要 + 方法节 | 核对标题、作者、编号；确认它是 `P(user)` 方向 |
| arXiv **2605.24941**（MEMDRIFT） | §2.4 反面证据 | **仅摘要级** | 必须打开原文，确认"隐性引导向量"的表述与数据（0.38–0.83 vs 0.05–0.12）准确 |
| arXiv **2607.28818**（AI 伴侣崩塌） | §2.5 实测支持 | **仅摘要级** | 必须打开原文，确认 44.4% 与 0.214–0.250 这两个数字，以及 PR₃ 指标定义 |
| Park et al. 2023 / Zhong et al. 2024 | 基线复现 | 机制级 | 确认 `recency` 衰减常数与 MB 的 `S` 初始化 |

**为什么要命**：只要有一个编号写错，或一个数字引错，整篇的可信度归零——而这是最容易被第一个读者抓到的地方。核对完把"摘要级"标注换掉，或在文中保留"as reported in the abstract"。

**做法**：把每一处引用改成脚注式（编号 + 一句话说明我读到了哪一层），宁可显得保守。

### A2 不要说"定理"

我已经把正文里的"结构定理"全部降级为"结构性质"（0 处残留）。理由是：

T1（饱和于 k）和 T2（路径无关）是 top-k 作为**选择算子**的平凡推论。任何懂检索的人三秒就能推出来。写成"定理"，审稿人第一句就是"这是 trivial 的"。

正确的说法是：**structurally trivial, empirically neglected**（数学上平凡，但没人把它当作缺陷来测量）。这个说法既诚实又有攻击性——因为"平凡"和"没人测"同时成立，才是真正的问题。

### A3 任何地方都不能暗示跑过 LLM

本机 API key 返回 401，LLM 行为层**完全未验证**。这条已经在 README 的 "What this does **not** show" 和报告 §8 的 R1 里写明。

发布前全文搜索这几个词，确保没有残留：`实验证明`、`we show that LLMs`、`empirically validated`、`our results demonstrate`。改成 `we measure (in simulation)`、`mechanism-level`。

**AI 辅助声明**：建议在 README 末尾加一段，说明研究流程中使用了 AI 辅助（文献检索、代码、写作），并明确哪些环节是人工核验的。这既是诚信，也是保护——比被人发现要好得多。

### A4 图表必须自包含（已修）

原来的 SVG 用 `fill="var(--viz-series-1)"`，那是**对话渲染环境**的 CSS 变量。GitHub 把 SVG 当 `<img>` 渲染，外部变量不存在 → `stroke` 解析成 `unset` → **整张图空白**，而且不报错。

已改为自包含 `<style>` + `prefers-color-scheme` 双配色，现在 `grep -c "var(--" reports/*.svg` 全部为 0。CI 里也加了这条断言，防止以后改回去。

**这是最容易静默失败的一类问题**：本地看得见，GitHub 上是空白，而你不会去点开自己的图。

### A5 文件名 ASCII 化

中文文件名能用，但在 URL、`git clone` 后的路径、别人引用你的文件时会变成 `%E5%81%8F...` 这种编码。已处理：

- `docs/report.zh.md`（原 `偏好动力学研究报告_2026-12.md`）
- `README.md`（英文）/ `README.zh.md`（中文）

---

## B. 可信度项：决定别人信不信

### B1 基线必须显得"强"，不是"弱"

第一个质疑永远是"你的 baseline 是稻草人"。当前已经做了两件事，**要在 README 显眼处讲出来**：

1. `relevance` 用**完美话题分类器**（同轴判为高相关），比真实的字符相似度更强
2. 三个基线的参数逐一对齐论文（GA 的三项等权、MB 的 `S=1+access`）

**建议再加一招**：加一个 `--strict` 模式，把 k 拉到 128、relevance 设为完美，跑同一组判据，把"结果不变"写成一行输出。这是对"稻草人"指控最直接的回答。

### B2 每条判据都要写"失败意味着什么"

报告 §7 已经有 H1–H7 的"失败意味着什么"格式。这个格式本身就是学术诚实的信号——它说明作者知道自己的主张会被怎么推翻。

发布时保留这个格式，不要只留"预期"那一栏。

### B3 与 PAMU 的界必须放在显眼位置

不要藏在 §2.3。建议放进 README 的 Scope 表格附近，一句话说清：

> PAMU maintains `P(user)` — it adapts to a drifting human. This work maintains `P(agent → user)` — it lets the agent be changed by a human. Opposite directions.

否则第一条评论就是"已有工作"（novelty objection），而你没机会解释。

### B4 Zenodo DOI：没有 DOI 就不算"发表"

GitHub 仓库本身不可引用。流程：

1. 建 repo，推到 GitHub
2. 在 Zenodo 设置里把 repo 打开（Settings → Webhooks → Zenodo，或 zenodo.org 里连 GitHub 账号）
3. 打 tag `v0.1.0`，推 tag
4. Zenodo 自动生成 DOI，把徽章加到 README

只有拿到 DOI，别人才能在论文里引你。这一步免费、5 分钟，很多人漏掉。

### B5 分离许可

代码 MIT，文档 CC BY 4.0（已写入 `LICENSE` 末尾）。研究类 repo 的建议做法：代码要宽松（让人用），文档要署名（让人引）。

---

## C. 运营项：决定有没有人看见

### C1 先想清楚形态：repo 还是预印本

| 形态 | 适合度 | 理由 |
|---|---|---|
| **GitHub repo + 长文** | ✅ 当前最合适 | 没有 LLM 实验，投 arXiv cs.CL 会被拒或低分 |
| arXiv 预印本 | ❌ 暂不建议 | 缺行为层验证，审稿人会问"你的模型有什么预测差异" |
| Workshop paper | ⭕ 半年后 | 补完 LLM 实验后，投 agent / memory 方向 workshop 更合适 |
| 技术博客 | ✅ 推荐配套 | 长文放 arXiv 太重，博客是这类"诊断工具"最好的载体 |

**我的判断**：现在发 repo，不发预印本。等 T2 在真实模型上跑出非零差值，再谈论文。否则你会用一篇没有行为证据的稿子换一个差的评审记录。

### C2 具体发布命令

```bash
cd prefdyn-lab
git init
git add .
git commit -m "prefdyn-lab v0.1.0: structural diagnostics for relational state"
git branch -M main
git remote add origin git@github.com:<USER>/prefdyn-lab.git
git push -u origin main

git tag -a v0.1.0 -m "v0.1.0 mechanism-level results"
git push origin v0.1.0
```

**提交策略**：不要伪造多段开发历史。一个诚实的初始 commit + 后续真实迭代，比精心编排的假历史可信。

### C3 仓库设置

- **Topics**（决定能不能被搜到）：`llm-agents` `agent-memory` `memory-architecture` `preference-dynamics` `trust-dynamics` `reproducibility` `python` `no-dependencies`
- **Description**：一句话，不要营销腔。建议：
  > Five objective diagnostics showing retrieval-based agent memory cannot represent a relational state. Dependency-free, reproducible in 2 seconds.
- **Social preview 图**：用 `reports/t5_gradient.svg` 转 PNG（那是全文最有说服力的一张）
- **不要**开 Discussions（没人力维护时，空 Discussions 比没有更糟）

### C4 期望管理

第一条 issue 大概率是这三类之一，提前准备回复：

1. **"baseline 是稻草人"** → 指向"perfect topic classifier"和 `--strict` 的结果
2. **"这是 trivial"** → 承认数学平凡，强调"平凡但无人测量"，并给出 T5（非平凡）
3. **"没有 LLM 实验"** → 承认，指向跨会话门（§6.4 最后一条）作为最关键的未完成项

**不要在 README 里说"推翻了主流架构"**。只说你做了什么：给出五个可自动计算的诊断。让人自己得出结论，比你说出来有效。

---

## D. 发布前最后的自检

```bash
cd prefdyn-lab
python run_all.py                      # 2 秒
python -m unittest discover tests -v   # 13 项应全绿
grep -rc "var(--" reports/*.svg        # 必须全 0
grep -rn "定理" . --include=*.md --exclude=PUBLISHING.md --exclude=AUDIT.md  # 必须 0
# 注意：PUBLISHING.md 与 AUDIT.md 本身在讨论这个词，必须排除，否则自检永远失败
grep -rn "REPLACE_" .                 # 只剩 CITATION.cff / LICENSE 的占位符
```

**只能由你完成的三件事**（我无法代做）：

1. 填 `CITATION.cff` 的作者、ORCID、仓库 URL（现在全是 `REPLACE_` 占位）
2. 填 `LICENSE` 的版权人（现在是 `<AUTHOR_NAME>`）
3. 逐条核对 A1 表里的四个引用 —— **这一项最花时间，也最不能省**

---

## 一句话

这份工作从"一个想法"到"可发布的 repo"，缺的不是更多内容，是**三件事**：引用核实、口径降级（定理→性质）、以及对"未跑 LLM"的持续明示。

前两件我已经做了能做的部分；第三件不是一次性动作，是**每一句话都要守住的边界**。
