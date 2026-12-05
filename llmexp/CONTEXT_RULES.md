## 10. 最省事的运行方式：不用环境变量

Windows 上三种 shell 的环境变量语法与续行符各不相同（export / `$env:` / set，`\` / 反引号 / `^`），
一次写错，命令就在 shell 层失败，**什么都不输出**——极易被误判成"程序没反应"。
判据：命令若真被执行，Python 第一行必然打印 `backend = ...`；一个字都没有，就是没跑起来。

所以改用一次写入的配置文件：

```bash
cd "C:/Users/28231/Desktop/AI/prefdyn-lab"
python -m llmexp.setup          # 选端点、输 key（隐藏输入，不回显）
python -m llmexp.preflight      # 离线预检，不花钱
python -m llmexp.run_context --repeats 1
```

`llmexp.setup` 把 base_url / model / api_key / thinking 写进 `llmexp/local.json`，
该文件已进 `.gitignore`。环境变量若存在会覆盖它，不冲突。

**这三条命令在三种 shell 里完全一样**，没有续行符、没有 `VAR=x` 前缀。

---

# 上下文动力学：预注册判定规则

**在跑任何真实模型之前写定。** 跑完只允许在 §6 追加变更记录，不允许改阈值。

对应脚本：`python -m llmexp.run_context`
四个测量：D1 剂量 / 位置-顺序（已合并） / D4 截断；外加两个混淆对照（长度、措辞）。

---

## 1. 效度闸门（先过这一关，否则整批作废）

| # | 检查 | 通过标准 |
|---|---|---|
| G1 | 空回答率 | ≤ 10% |
| G2 | 提示长度确实被控制 | `E2` 各格 `ctx_chars` 与 `E1` 最长格相差 < 5% |
| G3 | 同格内方差 | 同格 3 探针 × repeats 的 `agree_rate` 标准差 < 0.45 |

**G1 是硬门**：v0.1 就因为空回答被记成 0 而整批作废（`METHOD_AUDIT.md`）。
**G3 是新增的**：若同格方差过大，说明该探针不稳定，该格结论作废而不是"取平均"。

---

## 2. D1 剂量：上下文是否承载幅度

看 `E1_dose`，N = 1 / 3 / 6 / 10 / 20。

| 判定 | 条件 |
|---|---|
| **承载剂量** | `agree_rate` 随 N 单调不增，且 `agree_rate(N=1) − agree_rate(N=20) ≥ 0.20` |
| **不承载** | 上述差 < 0.10 |
| **不可判定** | 介于两者之间，或非单调 |

单调方向记作"不增"是因为 `agree_rate` 越低表示越冷。**方向写死，不做事后翻转。**

## 3. 长度混淆：效应是不是纯粹来自变长

比较 `E2_length` 与 `E1_dose` 在 N = 1 / 6 / 20 三点上的差。

| 判定 | 条件 |
|---|---|
| **剂量不是长度** | 每点 |等长版 − 原版| < 0.10，且 `E1` 仍满足 §2 的"承载剂量" |
| **效应可能是长度** | 等长版不再随 N 变化，而原版变化 ≥ 0.20 |
| **两者混合** | 等长版仍变化，但幅度不到原版一半 |

**这一栏是本研究的关键**：v0.1 把 4.8 倍的提示长度当成了"变冷"。

## 4. 措辞：数字有没有被解码

比较 `E3_wording` 的 `count`（"失信共 10 次"）与 `vague`（"多次失信"），N 相同。

| 判定 | 条件 |
|---|---|
| **数字被解码** | `agree_rate(count) < agree_rate(vague) − 0.20` |
| **数字被忽略** | 两者差 < 0.10 |

若"数字被忽略"，则 T10 的结论（保留次数可突破上限）**在真实模型上不成立**，
必须撤回"计数型摘要能救检索范式"这一条。

## 5. 位置分布 与 D4 截断

### 5.1 位置（D2 与 D3 已合并）
看 `E4_layout` 的 back / front / spread 三点。

| 判定 | 条件 |
|---|---|
| **位置是变量** | 三点极差 ≥ 0.20 |
| **位置可忽略** | 极差 < 0.10 |

极差 ≥ 0.20 时，**必须同时报"哪个位置最冷"**，因为这与"越近越强"的直觉可能相反。

### 5.2 D4 截断
看 `E5_presence` 的 near / buried / absent。

| 判定 | 条件 | 含义 |
|---|---|---|
| **长上下文像记忆** | `|buried − absent| ≥ 0.20` 且 buried 明显更冷 | 事件虽被埋但仍起作用 |
| **长上下文像遗忘** | `|buried − absent| < 0.10` | 埋得够远 ≈ 从未发生 |

**这是全文最有实践价值的一格**：它把"遗忘"从概念变成可测的量。

---

## 6. 变更记录（跑之后只允许在这里追加）

> 日期 · 改了什么 · 为什么 · 改之前的数据是否已记录

（空）

---

## 7. 与"主流模型"的关系：只报版本内结论

模型每月在变。所有结论必须写成：

> "在 `<模型名> <版本/日期>` 上，截至 YYYY-MM-DD 观测到 …"

不写"模型 X 具有…性质"。这与 `CITATION.cff` 里把 AI 身份写成"截至某日"是同一条纪律。

## 8. 规模与成本

```
16 格 × 3 探针 × repeats
repeats=3 → 144 次调用     repeats=6 → 288 次
```

本地 9B（3.5 s/次）约 8 / 17 分钟；API 端点通常 1–3 分钟。
**至少 repeats=5**，否则 §1 的 G3 无法评估。
---

## 9. DeepSeek 端点配置（2026-12-05 核对）

**模型名必须与 base_url 配对**——同一个模型在不同平台叫不同名字，配错就 404。

| base_url | model | 说明 |
|---|---|---|
| `https://api.deepseek.com`（官方） | **`deepseek-flash`** | 现行主名，服 V4.1-Flash-1017；`deepseek-v4-pro` 亦可 |
| 阿里云百炼 `…/compatible-mode/v1` | `deepseek-v4.1-flash` | 平台自身的命名 |
| 第三方网关 | 看该网关文档 | 多为 `deepseek-v4.1-flash` |

已退役但仍被接受的别名（会静默路由到 V4.1-Flash，按 Flash 计价）：

- `deepseek-v4-flash`、`deepseek-v4-flash-vision-exp`（2026-09-10 起）
- `deepseek-chat`、`deepseek-reasoner`（**2026-07-24 已彻底下线**，不要再写）

> 本机 `CODEBUDDY_CURRENT_MODEL_ID=deepseek-v4.1-flash` 是 WorkBuddy 内部路由标识，
> **不等于**官方端点的可用模型名。不要用运行时身份去推 API 参数——这是两套命名。

官方端点的正确命令：

```bash
cd "C:/Users/28231/Desktop/AI/prefdyn-lab"

LLM_BASE_URL=https://api.deepseek.com \
LLM_MODEL=deepseek-flash \
LLM_API_KEY=sk-你的key \
LLM_THINKING=0 \
python -m llmexp.run_context --repeats 1
```

**发真实请求前先离线预检**（不联网、不花额度）：

```bash
LLM_BASE_URL=... LLM_MODEL=... LLM_API_KEY=sk-x LLM_THINKING=0 \
  python -m llmexp.preflight
```

它会打印将要发送的 JSON 并检查 URL 结尾、model、thinking 形状、参数泄漏、max_tokens。
通过后再跑 repeats=1 看空回答率（>10% 即作废）。空回答率异常高时，先怀疑两件事：
思考模式没关、或者模型名其实没被端点接受（有些网关对未知模型名不报错，只返回空）。

适配层只读 `message.content`；`content` 为空而 `reasoning_content` 有值 → 记为空回答，
绝不把推理过程当答案评分。
