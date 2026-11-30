# KPI Forensics

**An AI agent that investigates why a fintech KPI moved, and is not allowed to make up a single number.**

> Project #1 (compliance MCP server) controls what an AI agent is allowed to *do*.
> KPI Forensics controls what an AI agent is allowed to *claim*.

When activation or card-authorisation rates drop, analysts spend hours separating a real problem from the usual suspects: tracking loss, late partitions, a bank holiday, or a traffic-mix shift. LLMs are good at running that checklist and writing the memo, but bad at arithmetic, and a hallucinated "12% drop in Android" sends the wrong team to the wrong fire. KPI Forensics runs every calculation deterministically, lets the model cite results only by ID, and rejects any memo containing a number the engine did not compute.

![demo](docs/demo.gif)
<!-- GIF placeholder: record the inbox → S01 incident → hover a number → /evals path. -->

## Results

These are the dev split results: 30 synthetic scenarios on seed 42, run offline with the deterministic agent. Regenerate the table with `uv run python scripts/results_table.py`.

| Metric | Target | Dev (deterministic) | Dev (LLM) | Holdout |
|---|---|---|---|---|
| class_accuracy | >= 0.85 | 0.8 | not run | not run |
| top1_accuracy_easy_medium | >= 0.8 | 0.8333 | not run | not run |
| top3_accuracy | >= 0.9 | 0.7647 | not run | not run |
| false_alarm_rate | <= 0.05 | 0.0 | not run | not run |
| explained_share_error_median | <= 0.05 | 0.0395 | not run | not run |
| linter_violations | <= 0 | 0 | not run | not run |
| memo_fidelity | >= 1.0 | 1.0 | not run | not run |

Two targets are missed: class accuracy and top-3 segment accuracy. [eval/FAILURES.md](eval/FAILURES.md) explains every miss. No threshold was loosened to hit a target. In short, three injected effects sit at or below the 3σ detection floor; one segment sits exactly on the 30% "localized" boundary; and one bank holiday has no prior occurrence in the 90-day window to learn from.

The null calibration also passes: 2 alerts over 200 pure-noise days, inside the binomial 95% interval of 0 to 2.

The LLM column is empty because no API key was available when this was built (see [Running the LLM agent](#running-the-llm-agent)). The holdout split has not been authored or run yet.

## How the numeric firewall works

Every tool (detect, decompose, localize, reconcile) computes in Python or SQL and registers each output in an **evidence ledger**. Each entry carries an `ev_id`, a formula, its inputs and a code reference. The agent sees only those IDs. In its prose it writes placeholders such as `{{ev:0042}}`, never digits.

A **linter** rejects any memo containing a bare number or number word that is not an allowed name (`app_version=7.3`, `S01`). After two failed retries, a deterministic template writes the memo instead. A **renderer** then substitutes the ledger values.

The **class** comes from a fixed decision table over ledger facts, not from the model. The result: a reader can hover any number in the web demo and see exactly how it was computed.

## Architecture

```mermaid
flowchart LR
  G[Synthetic world<br/>generator + injector] --> C[(DuckDB / Parquet cubes)]
  C --> E[Deterministic engine<br/>detect · decompose · localize · triage]
  E -->|every number| L[(Evidence ledger<br/>ev_id · formula · inputs)]
  L -->|ev_ids only| A[Agent<br/>deterministic or LLM]
  A -->|"prose with {{ev:NNNN}}"| N{Number linter}
  N -->|pass| R[Renderer] --> M[Memo + web demo]
  N -->|fail ×2| T[Template memo] --> R
  E --> D[Decision table] -->|class, owner, action| M
```

Main parts of `src/kf`:
- `generator/`: a 90-day fintech world with common random numbers, so a counterfactual differs only where an injection acts.
- `inject/`: scenario YAML and ground truth.
- `detect/`: same-weekday median baseline, robust z, binomial z, CUSUM.
- `decompose/`: funnel log-decomposition, mix/rate, adapted Adtributor with hierarchy collapse.
- `triage/`: completeness, calendar, client/server reconciliation, decision table.
- `ledger/`: evidence ledger, renderer, linter.
- `agent/`: tool layer, deterministic and LLM loops.
- `eval/`: runner, scoring, null calibration.

The web app (`web/`, built with Vite, React, Tailwind and Recharts) reads static JSON from `kf export-demo` and makes no runtime LLM calls.

## Quick start

```bash
uv sync
```

```bash
uv run kf generate --seed 42
```

```bash
uv run kf eval --split dev
```

```bash
uv run kf investigate S01
```

```bash
uv run kf export-demo && cd web && npm install && npm run dev
```

Tests: `uv run pytest -q -m "not slow"` runs the fast suite, and `uv run pytest -q` runs everything, including all 30 scenarios and calibration.

### Running the LLM agent

```bash
uv sync --extra llm
```

```bash
ANTHROPIC_API_KEY=... KF_CHEAP_MODEL=... uv run kf eval --split dev --agent both --record
```

Recorded responses are cached in `eval/llm_cache/` keyed by a hash of the request, so CI replays them offline at no cost.

## Limitations

- **Synthetic data only.** The world is realistic in structure (staged rollouts, vendor routing, payday cycles, late partitions) but generated by the same team that wrote the detector. The holdout split exists to limit that bias, and it has not been run yet.
- **Daily grain.** Outages shorter than about half a day on a 30% segment fall below 3σ and are missed (S05). Hourly cubes would fix this.
- **Calendar effects need history.** The first occurrence of a holiday cannot be called "expected" (S20).
- **The pair drill crosses only the top two dimensions.** Interactions involving a third-ranked dimension get partial credit (S10).
- **The LLM agent is untested here.** The ablation needs a recorded run.

## What changes with real data

- **Warehouse adapters.** Replace `cubes/store.py` with Snowflake, BigQuery or Databricks reads of pre-aggregated daily cubes. The engine needs only `(date, dims…, num, den)`.
- **dbt metrics.** Generate `config/metrics.yaml` from the dbt semantic layer, so metric definitions stay in one place.
- **Context feeds.** Pull deploys, experiments, campaigns and vendor status from real APIs instead of CSVs.
- **Alerting.** Post the verdict card to Slack, with the memo and a link to the incident page.
- **Calibration.** Fit thresholds per metric on a year of history rather than 90 synthetic days.
