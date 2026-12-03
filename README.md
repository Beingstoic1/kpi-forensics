# KPI Forensics

**An AI agent that investigates why a fintech KPI moved, and is not allowed to make up a single number.**

> Project #1 (compliance MCP server) controls what an AI agent is allowed to *do*.
> KPI Forensics controls what an AI agent is allowed to *claim*.

When activation or card-authorisation rates drop, analysts spend hours separating a real problem from the usual suspects: tracking loss, late partitions, a bank holiday, or a traffic-mix shift. LLMs are good at running that checklist and writing the memo, but bad at arithmetic, and a hallucinated "12% drop in Android" sends the wrong team to the wrong fire. KPI Forensics runs every calculation deterministically, lets the model cite results only by ID, and rejects any memo containing a number the engine did not compute.

**Live demo: [beingstoic1.github.io/kpi-forensics](https://beingstoic1.github.io/kpi-forensics/)**. It is a static site built from `kf export-demo` and `kf demo`, so every number on it is a ledger value you can hover.

| Home | Incident |
|---|---|
| [![Home page](docs/screenshots/home.png)](https://beingstoic1.github.io/kpi-forensics/) | [![S01 incident page](docs/screenshots/incident.png)](https://beingstoic1.github.io/kpi-forensics/#/incident/S01_ios_sdk_loss_7_3) |
| **Incidents** | **Evaluation (dark mode)** |
| [![Incident inbox](docs/screenshots/inbox.png)](https://beingstoic1.github.io/kpi-forensics/#/inbox) | [![Evaluation page](docs/screenshots/evals-dark.png)](https://beingstoic1.github.io/kpi-forensics/#/evals) |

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

The site deploys to GitHub Pages on every push to `main` (`.github/workflows/pages.yml`). It builds `web/` with relative asset paths and hash routes, so the same `web/dist` also works from any static host or subfolder.

Tests: `uv run pytest -q -m "not slow"` runs the fast suite, and `uv run pytest -q` runs everything, including all 30 scenarios and calibration.

### See it run end to end: `kf demo`

```bash
uv run kf demo
```

That single command runs the realistic loop on files.

1. **Generate.** It writes a complete fintech warehouse export to `data/raw/fintech-demo/` (git-ignored). The tables are:
   - `users`: 197k signups.
   - `server_events`: 473k backend funnel events.
   - `client_events`: app-SDK activations.
   - `auth_transactions`: 3.4M card authorisations, each approved or declined with a code.
   - `pipeline_loads`: daily partition load log.
   - `context/`: deploys, experiments, campaigns, vendor incidents, holidays and incident notes.
   - `answer_key.yaml`

   The export is one 90-day world that holds 8 planted incidents (reusing the dev scenarios unchanged) plus the world's natural events: two bank holidays, pre-payday declines and the immature tail at the data cut.
2. **Ingest.** DuckDB rebuilds the daily cubes from the raw tables alone. A test checks that they are identical to the generator's cubes.
3. **Scan and investigate.** Nobody supplies a date. The engine scans every day of both metrics and investigates each new alert.
4. **Score.** The answer key is read only now, to score what was found. The report goes to `eval/reports/demo_fintech-demo.md`, and every run goes to the web inbox and the Evals page.

Current result: 13 of 14 incidents detected and 12 of 14 classified correctly, with every planted incident found and classified correctly. There were 4 new alerts outside the key: 3 pre-payday days the engine correctly called CALENDAR_EXPECTED, and 1 false alarm. Linter violations: 0. Add `--csv` to `kf demo-data` to get CSV copies of the raw tables.

`scripts/run_all.sh` runs everything in sequence:
- lint and types;
- the full test suite;
- calibration;
- the dev eval;
- the gallery;
- the raw-data demo;
- the web build.

### Public datasets

`uv run kf datasets` lists what can be ingested. Download a dataset's files to `data/raw/<name>/`, then run `kf ingest <name>`, `kf scan <name>` and `kf demo --dataset <name>`.

To add any other public CSV or Parquet dataset, write a mapping in `config/datasets/` (DuckDB SQL for the date, dimensions and measures) and add the metric in `config/metrics.yaml`; no Python is needed. [config/datasets/README.md](config/datasets/README.md) has the recipe and explains what makes a dataset a good fit. Mappings for PaySim and the Sparkov credit-card set are included, and both are tested on schema-identical fixtures. Both have also been run in full, and every alert is in the [live inbox](https://beingstoic1.github.io/kpi-forensics/#/inbox):

- **Sparkov** ([kartik2112/fraud-detection](https://www.kaggle.com/datasets/kartik2112/fraud-detection), CC0; generator by Brandon Harris): `fraudTrain.csv`, 1.3M transactions from 2019-01-01 to 2020-06-21, raised 31 alert days. Most are RATE_CHANGE_BROAD, because the generator makes fraud in per-card sprees with no segment effect and daily fraud counts are tiny (0 to 41). Six are DATA_PIPELINE calls on post-peak volume after Labor Day and the holidays: the same false positive seen on IEEE-CIS.
- **PaySim** ([ealaxi/paysim1](https://www.kaggle.com/datasets/ealaxi/paysim1), CC BY-SA 4.0; E. A. Lopez-Rojas, A. Elmir and S. Axelsson, *PaySim: A financial mobile money simulator for fraud detection*, 2016): 6.4M transactions over 31 days, so only the last 3 days can be scanned. Both alerts are DATA_PIPELINE, correctly: legitimate volume collapses after day 17 while fraud stays near 260 a day, and on day 31 every one of the 282 transactions is fraud.

#### IEEE-CIS (real card payments)

The engine also runs on the [IEEE-CIS Fraud Detection](https://www.kaggle.com/competitions/ieee-fraud-detection) dataset: about 590k real card-not-present payments from Vesta over six months. The metric is `fraud_rate` (frauds / transactions). Its dimensions are product, card network, card type, device type, email-domain group and amount band.

The data is not redistributed. To get it:
1. Accept the competition rules on Kaggle.
2. Download `train_transaction.csv` and `train_identity.csv`.
3. Put both in `data/raw/ieee-cis/`.

Then run:

```bash
uv run kf ingest ieee-cis
```

```bash
uv run kf scan ieee-cis
```

```bash
uv run kf analyze ieee-cis --date 2018-03-14 --export
```

`ingest` uses DuckDB to build a daily cube in `data/cubes/ieee-cis/`. `scan` lists every day the detector alerts on. `analyze` writes the memo; with `--export` it also adds the run to the web inbox, tagged "real data". (The date above is an example; pick one from the `scan` output.)

There is no ground truth here, so these runs are not scored. A full scan raises 9 alert days, all exported to the [live inbox](https://beingstoic1.github.io/kpi-forensics/#/inbox). Three are almost certainly wrong DATA_PIPELINE calls: holiday-season volume swings look like missing partitions when a dataset has no holiday calendar and no load log. [eval/FAILURES.md](eval/FAILURES.md#real-data-ieee-cis-fraud_rate-2026-12-03-not-scored) has the details.

`TransactionDT` is only a seconds offset, so day 1 is assumed to be 2017-12-01, the usual community convention. Weekday labels are assumed too. Detection itself does not depend on this, because the baseline compares days exactly 7 apart.

The calendar and client/server checks do not apply. Completeness is checked on the transaction and identity row counts.

### Running the LLM agent

```bash
uv sync --extra llm
```

```bash
ANTHROPIC_API_KEY=... KF_CHEAP_MODEL=... uv run kf eval --split dev --agent both --record
```

Recorded responses are cached in `eval/llm_cache/` keyed by a hash of the request, so CI replays them offline at no cost.

## Limitations

- **Scored on synthetic data only.** The IEEE-CIS adapter runs on real payments but has no ground truth to score against. The world is realistic in structure (staged rollouts, vendor routing, payday cycles, late partitions) but generated by the same team that wrote the detector. The holdout split exists to limit that bias, and it has not been run yet.
- **Completeness needs a load log on real data.** Without one, a genuine volume dip (New Year's Eve on IEEE-CIS) is read as a missing partition.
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
