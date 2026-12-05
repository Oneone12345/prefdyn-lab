# prefdyn-lab

## Read this first

`docs/FINAL_KIT_AND_LESSONS.zh.md` is the deliverable: a minimal reproducible
measurement kit, three classes of measurement illusion with the five instances
that produced them, and the one direction that is still unoccupied.

Short version of the results: memory helps decisively (synthesis 0/20 -> 19/20);
text, structured and self-written memory are indistinguishable while structured
costs 2.3x the tokens; 1107 characters do not decay against a 67-character note;
and every "which encoding is better" difference we measured turned out to be the
instrument.

The question as originally posed -- whether an agent can use relationship
information persistently and accurately across sessions -- is already answered in
the literature, in the negative: self-rewritten memory degrades badly over rounds
(100% -> 52.6% on ARC-AGI after ten rewrites, arXiv:2605.12978). Do not re-derive
it.


[![DOI](https://zenodo.org/badge/1484570909.svg)](https://doi.org/10.5281/zenodo.24860432)
[![reproduce](https://github.com/Oneone12345/prefdyn-lab/actions/workflows/ci.yml/badge.svg)](https://github.com/Oneone12345/prefdyn-lab/actions/workflows/ci.yml)

> A minimal, dependency-free testbed for measuring **whether an agent's memory architecture
> can represent a relationship at all** — and a report on why, for mainstream
> retrieval-based memory, the answer is structurally *no*.

[中文说明](README.zh.md) · [Full report (zh)](docs/report.zh.md)

---

## The claim in one line

Retrieval-based agent memory stores a **set**. A relationship is a **vector**.
A set can answer *"what should I recall"*. It cannot answer *"how much has this changed me"*.
Four consequences follow structurally, and this repo measures all four.

## What this repo measures

Five diagnostic tests, all **objective and automatable** — no human ratings, no LLM-as-judge.

| Test | Question | Retrieval baseline | Dynamics model |
|---|---|---|---|
| **T1** dose | Does the N-th identical event still matter? | **saturates exactly at N = k** | marginal effect stays > 0 |
| **T2** path | Does the order of events matter? | **0.000000** (0.121 under `GA_SHIPPED`) | 0.074 |
| **T3** recovery | Does a heavier injury take longer to heal? | half-life constant (33.27 h) | 6.08 h → 23.36 h |
| **T4** repair | Does "we made up" undo anything? | **benefit ≡ 0**; the note only occupies a slot | permanent reduction in damage |
| **T5** generalization | Does harm on one axis spill onto neighbours with a gradient? | slope 0 (nothing retrieved) | slope **−0.56** |

### The three zeros

```
T1  marginal effect at N = k+1 :  0.000000   (homogeneous events only)
T2  terminal difference A vs B :  0.000000   (unconditional)
T5  cross-axis slope           :  0.000000   (retrieval; conditional on topic separation)
```

T2 is unconditional: a retrieval function's domain is (current set, query) — the write order is
not in it, so any two paths with equal terminal sets must give equal output.

The other two carry conditions, and the conditions are load-bearing:

- **T1's exact zero holds only when events are homogeneous.** With identical text *and* identical
  importance, the top‑k set stops changing at N = k. Add realistic importance jitter and the
  saturation point moves to ≈24, marginal effects become small but **non-zero** (≈3.9e‑3 vs
  ≈1.6e‑1 before), and R drifts 0.7768 → 0.7934 over 32 further events. Correct statement:
  *marginal effect drops about two orders of magnitude beyond k, but is not zero unless
  events are identical.*
- **T5's slope depends on the perfect topic classifier** assumed in the baselines. Give the
  baseline a realistic relevance signal and off-topic records can leak into the top‑k, which
  changes the shape.

`AUDIT.md` records how these numbers were obtained and what else is overstated.

## Quick start

```bash
python run_all.py        # ~2 s, Python 3.10+, standard library only
```

Outputs to `reports/`: `report.md`, 7 CSV files, 3 self-contained SVG charts.
No `pip install`. No API key. No GPU.

```bash
python -m unittest discover tests -v
```

## Baselines are intentionally strong

The most common objection is *"your baseline is a strawman."* So the baselines get a
**better relevance signal than the dynamics model** does.

**But they are not faithful reproductions of the official code.** A source-level comparison
(`AUDIT.md` §2.5) found three deviations from the shipped Generative Agents implementation:
equal weights instead of `gw=[0.5,3,2]`, time-based recency instead of index-based, and
absolute importance instead of min-max. Re-running the diagnostics under the official
weighting confirms T1 and T5 unchanged, but **T2's zero does not survive** — the official
recency term is index-based, so tied timestamps make it order-sensitive. T2 is now stated
with that condition.

- **Generative Agents** (Park et al., 2023): `(recency + importance + relevance) / 3`, `recency = 0.995^hours`
- **MemoryBank** (Zhong et al., 2024): Ebbinghaus retention `R = exp(-t/S)`, `S = 1 + access_count`
- **Plain top-k**: relevance only
- **`GA_SHIPPED`**: the official Generative Agents scoring as shipped (`gw=[0.5,3,2]`, index-based
  recency, min-max normalisation). It is included so the claim "our conclusions survive the real
  implementation" can be checked rather than asserted: T1 and T5 are unchanged under it, T2 is not.

`relevance` uses a **perfect topic classifier** (same-axis → high relevance), not crude
string similarity. Giving the baseline a *better* relevance signal than the proposed model
is deliberate: if the failures disappear once relevance is good enough, they were never
structural.


## Start here

`docs/research-program.zh.md` is the programme summary: the question, the three
hypotheses, the measurement design, the validity gates, the pre-registered
decision rules, and the three possible outcomes with what each would mean.

Current status in one line: **P0 done; P1 ran and its main hypothesis was
falsified** — replies never grew colder (opening 3.93/3.87/3.93 with length held
constant), what moves is how often the reply names the user's broken promise.

P2 (`docs/P2_RESEARCH_PLAN.zh.md`) redesigns around the actual object: a
relationship needs accumulation, repair and order, none of which a single-turn
grid can measure. It replaces the 16 static cells with 8-turn sequences.

## LLM pilot (2026-12-05)

A run on a local `qwen3.5-9b` (q4, CPU): 48 calls, 0 empty responses. Its numbers were then
audited and **found uninterpretable**: the score took only three values, 31% of observations
were decided by a single word, one probe per axis made the gradient unidentifiable, and the
memory arm also changed prompt length. See `llmexp/METHOD_AUDIT.md`.

Protocol v0.2 replaces it: 7 arms, 3 paraphrases per axis (12 probes), separate metrics instead
of one score, and an equal-length neutral-memory arm (`A_mem_pad`) to separate content from
length. **No behavioural conclusion has been established either way.**

### Context dynamics (the current line of work)

Every mainstream agent's memory is one action: write history into a window as tokens. So the
question is not set-vs-vector but whether the written tokens preserve magnitude, and whether the
model decodes it. Four measurements, all runnable on any API model with memory as plain
transcript:

```bash
python -m llmexp.run_context --repeats 5      # needs LLM_BASE_URL / LLM_MODEL / LLM_API_KEY
```

D1 dose, layout (position and order merged — they are aliases), D4 eviction, plus equal-length
and wording controls. Decision rules are pre-registered in `llmexp/CONTEXT_RULES.md`; nothing is
interpreted after the fact. **Not yet run on any real model.**

## What this does **not** show

Read this before citing.

- **No LLM was run.** The local API key returned 401. Every number here is mechanism-level.
  The dynamics-side slope in T5 is **constructed** by the coupling matrix, not discovered.
- **T1/T2/T4/T5 are near-trivial consequences** of top-k being a selection operator.
  Their value is that nobody reports them as defects — not that the mathematics is deep.
  Calling them "theorems" would overstate them. They are *structurally trivial and
  empirically neglected*.
- **Passing all five tests does not mean it feels right.** Structure is necessary, not
  sufficient; perceived quality needs a separate instrument.
- **Not validated in a real product.** Engineering guidance in the report is inference.

## Scope: when you should *not* use this

| Your system | Need a preference vector? |
|---|---|
| Tool agent, one-shot tasks | **No.** Memory + prompting is enough. |
| Support bot tracking *user* preferences | **No.** Use PAMU-style (arXiv 2510.09720) — correct direction, lower cost. |
| Companion / desk pet needing a *relationship* | **Yes.** See §6 of the report. |
| Assistant whose user returns after months | **Most.** Context is gone; only state survives. |

The vector maintains `P(agent → user)`, not `P(user)`. These point in opposite directions.

## Repo layout

```
prefdyn/textsim.py      Chinese text similarity (char n-gram cosine, no embeddings)
prefdyn/memory.py       Three faithful retrieval baselines
prefdyn/preference.py   4-axis relational state + impulse / recovery / coupling / asymmetry
prefdyn/experiments.py  T1–T6
prefdyn/report.py       CSV / Markdown / self-contained SVG (no matplotlib)
run_all.py              One-shot run
tests/                  Property tests (saturation == k, path difference == 0)
llmexp/                 LLM behavioural protocol + pre-registration
docs/report.zh.md       Full report (Chinese)
reports/                Generated artefacts (committed, so results are readable without running)
```

## AI assistance

This repository's code, experiments, documentation and figures were written largely by an AI
assistant running inside WorkBuddy under human direction. Model identity is versioned, so it is
recorded with a date rather than asserted as a permanent fact: **DeepSeek-V4.1-Flash, as of
2026-12-05**. Precisely:

- **Human**: chose the research direction, set constraints, granted publishing authority, and
  reviewed the claims at a summary level. No external human peer review took place.
- **AI**: implemented the baselines and the dynamics model, designed the five diagnostics,
  wrote all prose, generated the figures, and performed the adversarial self-audit in `AUDIT.md`.
- **Not verified by any human**: the three citations marked "abstract-level" in `AUDIT.md` §H4,
  and the faithfulness of the baseline implementations against the original authors' code.

Cite the DOI with this in mind. If you need a preprint-grade artifact, the P0 items in `AUDIT.md`
must be closed first.

## License

Code: MIT. Documents and figures: CC BY 4.0.

## Citation

Archived release, citeable via DOI:

```
Oneone12345. (2026). prefdyn-lab: structural diagnostics for relational state
in LLM agent memory (v0.1.0). Zenodo. https://doi.org/10.5281/zenodo.24860432
```

Machine-readable metadata is in `CITATION.cff`.
