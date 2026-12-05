# prefdyn-lab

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
| **T2** path | Does the order of events matter? | **always 0.000000** | 0.074 |
| **T3** recovery | Does a heavier injury take longer to heal? | half-life constant (33.27 h) | 6.08 h → 23.36 h |
| **T4** repair | Does "we made up" undo anything? | **benefit ≡ 0**; the note only occupies a slot | permanent reduction in damage |
| **T5** generalization | Does harm on one axis spill onto neighbours with a gradient? | slope 0 (nothing retrieved) | slope **−0.56** |

### The three zeros

```
T1  marginal effect at N = k+1 :  0.000000
T2  terminal difference A vs B :  0.000000
T5  cross-axis slope           :  0.000000
```

These are not small numbers. They are **exact**, and they follow from the definition of
top-k selection — not from any particular model, dataset, or hyperparameter.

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

The most common objection is *"your baseline is a strawman."* So the baselines are
implemented to be **at least as good as the published mechanism**, and in one respect
**better than the dynamics model**:

- **Generative Agents** (Park et al., 2023): `(recency + importance + relevance) / 3`, `recency = 0.995^hours`
- **MemoryBank** (Zhong et al., 2024): Ebbinghaus retention `R = exp(-t/S)`, `S = 1 + access_count`
- **Plain top-k**: relevance only

`relevance` uses a **perfect topic classifier** (same-axis → high relevance), not crude
string similarity. Giving the baseline a *better* relevance signal than the proposed model
is deliberate: if the failures disappear once relevance is good enough, they were never
structural.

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

## License

Code: MIT. Documents and figures: CC BY 4.0.

## Citation

Archived release, citeable via DOI:

```
Oneone12345. (2026). prefdyn-lab: structural diagnostics for relational state
in LLM agent memory (v0.1.0). Zenodo. https://doi.org/10.5281/zenodo.24860432
```

Machine-readable metadata is in `CITATION.cff`.
