# KPI Forensics — Build Specification

> **Audience:** Claude Code (primary builder), Gemini Flash (data, test and UI boilerplate).
> **Owner:** Shubham (product lead / reviewer).
> **Location:** this file lives at the repo root. `CLAUDE.md` points here. Treat every **MUST** as non-negotiable.

---

## 0. Mission

Build **KPI Forensics**, an AI-native root-cause analysis agent for fintech product metrics. When a KPI moves, it answers four questions within minutes:

1. **Is it real?** Separate a real change from a data pipeline gap, a tracking bug or an expected calendar effect.
2. **What kind of change is it?** A shift in traffic mix, a change in conversion rates, or both.
3. **Where is it?** The smallest set of segments that explains most of the move.
4. **What should we do?** Roll back, fix tracking, escalate to a vendor, or ignore.

The output is an **incident memo** in which every number traces to a deterministic computation, plus an **eval suite** that proves accuracy on injected incidents, including a blind holdout set.

**Portfolio positioning (use in the README):**
*Project #1 (compliance MCP server) controls what an AI agent is allowed to do. KPI Forensics controls what an AI agent is allowed to claim.*

**Non-goals:** generic chat with data, free-form SQL generation, forecasting, dashboards for their own sake, auth or multi-tenant features.

---

## 1. Architecture rules (the "numeric firewall") — MUST

| # | Rule |
|---|---|
| R1 | **All math is deterministic Python/SQL.** The LLM never computes, estimates, rounds or converts a number. |
| R2 | **The LLM never sees raw rows.** It only receives typed tool outputs (Pydantic v2 models). |
| R3 | **Evidence ledger.** Every number a tool produces is registered as `Evidence{ev_id, label, value, unit, formula, inputs_hash, sql_or_code_ref, created_by_tool}`. Tool outputs show values to the LLM *with* their `ev_id`. |
| R4 | **Placeholder-only output.** LLM prose references numbers only as `{{ev:0042}}`. A renderer substitutes formatted values (pct to 1dp, pp to 1dp, counts with thousands separators). |
| R5 | **Number linter (hard gate).** After generation, scan the LLM's raw text. Any digit outside a `{{ev:NNNN}}` placeholder fails, unless it appears in a run-specific **allowlist** built from categorical values in tool outputs (app versions like `7.3`, ISO dates, BIN-range labels). On failure: regenerate (max 2 retries), then fall back to the deterministic template memo. Log every violation. |
| R6 | **Verdicts are deterministic.** Classification, confidence and recommended action come from the decision table in §6. The LLM may explain or order them but cannot override them. |
| R7 | **Hypotheses must be verified.** An LLM hypothesis appears in the "Root cause" section only if a `test_hypothesis` tool call returned evidence supporting it. Anything else goes under "Unverified leads". |
| R8 | **Reproducibility.** Same seed and same scenario give byte-identical cubes, evidence and deterministic outputs. LLM calls are cached by `sha256(model + prompt + tools)` so CI runs offline. |
| R9 | **Metric definitions live only in `metrics.yaml`.** No metric formula may be hard-coded anywhere else. Tests enforce this. |
| R10 | **Honest evals.** Never hard-code expected answers. Never read `eval/holdout/**` during development. Report failures as they are. |

---

## 2. Tech stack

- **Python 3.12**, `uv` for environment and lockfile, `ruff` and `mypy --strict` on `src/`.
- **Data:** DuckDB (in-process), Pandas and NumPy, Parquet for cubes.
- **Stats:** SciPy, statsmodels, `ruptures` (optional, for change-point detection).
- **Schemas:** Pydantic v2. **CLI:** Typer. **Tests:** pytest, Hypothesis, pytest-cov.
- **LLM:** a provider interface `LLMClient` with `AnthropicClient` and `GeminiClient` implementations. Models are configured through env vars (`KF_AGENT_MODEL`, `KF_CHEAP_MODEL`); no model names are hard-coded. A `ReplayClient` serves cached responses. API keys (`ANTHROPIC_API_KEY`, `GEMINI_API_KEY`) live in `.env`, which is git-ignored and Read-denied for Claude Code. Default dev and eval runs to the cheap model; use the agent model for the final recorded runs.
- **Frontend:** Vite, React, TypeScript, Tailwind, Recharts. A static build reads `public/runs/*.json` and deploys to Vercel or GitHub Pages at $0.
- **CI:** GitHub Actions running lint, types, tests and the offline eval (replay mode). The README badge shows eval status.

---

## 3. Repository layout

```
kpi-forensics/
├── SPEC.md  CLAUDE.md  README.md  PLAN.md  pyproject.toml
├── config/
│   ├── metrics.yaml            # metric registry (single source of truth)
│   ├── dimensions.yaml         # dims, allowed values, hierarchies
│   └── generator.yaml          # base rates, seasonality, volumes
├── src/kf/
│   ├── generator/              # synthetic world (users, funnel, card auth, ledgers)
│   ├── inject/                 # scenario injector + scenario schema
│   ├── cubes/                  # aggregation to daily cubes (DuckDB SQL)
│   ├── metrics/                # registry loader + metric computation
│   ├── detect/                 # baseline, robust z, CUSUM, completeness
│   ├── decompose/              # funnel log-decomposition, mix/rate, Adtributor, pair drill
│   ├── triage/                 # client/server reconciliation, calendar, decision table
│   ├── ledger/                 # Evidence model, store, renderer, number linter
│   ├── agent/                  # tool registry, LLM loop, deterministic baseline agent
│   ├── memo/                   # memo schema, template memo, LLM memo renderer
│   ├── llm/                    # LLMClient, Anthropic, Gemini, Replay cache
│   ├── eval/                   # scoring, reports, ablation
│   └── cli.py
├── data/context/               # deploy_log.csv, experiment_log.csv, marketing_calendar.csv,
│                               # vendor_incidents.csv, bank_holidays.csv
├── scenarios/dev/*.yaml        # dev scenarios (tunable)
├── eval/holdout/*.yaml         # BLIND — lives outside the repo until the holdout milestone
├── tests/
├── web/                        # Vite React app
└── .claude/
    ├── settings.json           # permissions (deny holdout/.env) + hooks
    ├── hooks/                  # py-lint.sh, stop-tests.sh
    ├── agents/                 # stats-reviewer.md, eval-integrity-auditor.md
    └── skills/                 # session-close/SKILL.md
```

---

## 4. Synthetic world (`src/kf/generator`)

A UK/EU-style neobank simulated for **90 days**, seed-driven. Target: the generator finishes in under 60 seconds and keeps card transactions under 2M rows. Raw rows are git-ignored; only cubes and demo JSON are committed.

### 4.1 Users and dimensions
- **Daily signups:** $N_d = 2200 \cdot m_{dow(d)} \cdot m_{campaign(d)} \cdot \varepsilon_d$, with $\varepsilon_d \sim \mathrm{LogNormal}(0, 0.05)$. Day-of-week multipliers $m_{dow}$ for Mon–Sun: `[1.05, 1.03, 1.02, 1.00, 0.97, 0.85, 0.88]`.
- **country:** UK 0.55, IE 0.15, DE 0.20, FR 0.10.
- **platform:** ios 0.48, android 0.44, web 0.08.
- **channel:** organic 0.35, paid_social 0.25, referral 0.15, app_store_search 0.15, partner 0.10.
- **device_tier:** low 0.25, mid 0.45, high 0.30. Web users get `n/a`.
- **kyc_vendor:** `vendor_a` for UK and IE, `vendor_b` for DE and FR. This correlation is deliberate: it creates realistic attribution ambiguity between country and vendor.
- **app_version:** each mobile platform ships a release every ~14 days with a staged rollout (1% → 10% → 50% → 100% over 7 days). A user's version is the one current at signup.

### 4.2 Onboarding funnel (by signup cohort)
Steps: `signup → kyc_submitted → kyc_passed → card_ordered → card_activated`.

- **Step conversion:** logistic, $\mathrm{logit}(p_{k}) = \beta_{0,k} + \beta_{\text{channel}} + \beta_{\text{country}} + \beta_{\text{tier}} + u_d$, with a day random effect $u_d \sim \mathcal{N}(0, 0.03^2)$ that adds overdispersion so null days look realistic.
- **Target base rates:** kyc_submitted 0.78, kyc_passed 0.86, card_ordered 0.80, card_activated(48h) 0.72. That gives activation_rate_48h of roughly 0.39.
- **Channel effect:** paid_social has −0.5 logit at kyc_submitted and −0.3 at card_activated (low-intent traffic).
- **Step lags:** log-normal hours, so the 48h window matters and late cohorts are immature.

### 4.3 Client events vs. server ledger (needed for the instrumentation triage)
- **Server truth:** the `card_status_changes` table (`ACTIVE` timestamp).
- **Client event:** `card_activated` fires with baseline reliability 0.985 (normal SDK loss), independent per event.
- Both are aggregated into the cube as `activated_48h_server` and `activated_48h_client`.

### 4.4 Card authorization
- **Transaction volume:** activated users transact $\sim \mathrm{Poisson}(0.6)$ per day, times 1.4 on the UK last working day of the month and the day after (payday), with day-of-week effects.
- **Dimensions:** `bin_range` (6 labelled ranges, e.g. `BIN_R1`…`BIN_R6`), `txn_type` (pos, online, atm), `mcc_group` (5 groups), `three_ds` (y/n, online only), `acquirer_route` (route_1, route_2).
- **Base approval rate:** about 0.94, varying by bin_range (±1.5pp) and txn_type.
- **Decline codes (ISO 8583 style):** `51` insufficient funds (rises in the 5 days before payday), `05` do not honor, `91` issuer unavailable, `54` expired card, `57` not permitted, `14` invalid card.

### 4.5 Pipeline metadata
The `partitions` table holds `date, source, rows_loaded, loaded_at`. It exists so the completeness check and the late-data scenarios have something to test.

### 4.6 Cubes (`src/kf/cubes`, DuckDB SQL)
- **`cube_funnel_daily`:** `date, country, platform, app_version, channel, device_tier, kyc_vendor | signups, kyc_submitted, kyc_passed, card_ordered, activated_48h_client, activated_48h_server`.
- **`cube_auth_daily`:** `date, country, bin_range, txn_type, mcc_group, three_ds, acquirer_route | attempts, approvals, declines_51, declines_05, declines_91, declines_54, declines_57, declines_14`.
- **Rule:** all RCA math runs on cubes, which hold additive counts only. Ratios are always computed as $\sum \text{num} / \sum \text{den}$, never as an average of ratios.

---

## 5. Metric registry (`config/metrics.yaml`)

```yaml
activation_rate_48h:
  cube: cube_funnel_daily
  numerator: activated_48h_client      # what the dashboard shows
  numerator_truth: activated_48h_server
  denominator: signups
  tree: [kyc_submitted/signups, kyc_passed/kyc_submitted,
         card_ordered/kyc_passed, activated_48h_client/card_ordered]
  maturity_hours: 48
  dims: [country, platform, app_version, channel, device_tier, kyc_vendor]
  direction: higher_is_better
card_auth_rate:
  cube: cube_auth_daily
  numerator: approvals
  denominator: attempts
  dims: [country, bin_range, txn_type, mcc_group, three_ds, acquirer_route]
  direction: higher_is_better
kyc_pass_rate:            # stretch
  cube: cube_funnel_daily
  numerator: kyc_passed
  denominator: kyc_submitted
  dims: [country, platform, channel, kyc_vendor]
```

Tests MUST check that funnel-tree step rates multiply exactly to the top-level metric, to within $10^{-12}$.

---

## 6. Deterministic engine

### 6.1 Completeness and maturity (`detect/completeness.py`)
- **Completeness ratio:** $c_d = \frac{\text{rows}_d}{\mathrm{median}(\text{rows}_{d-7}, \text{rows}_{d-14}, \text{rows}_{d-21}, \text{rows}_{d-28})}$. If $c_d < 0.90$, flag `DATA_PIPELINE`.
- **Maturity:** if $d > \text{as\_of} - \text{maturity\_hours}$, flag `IMMATURE_COHORT`.

### 6.2 Anomaly detection (`detect/anomaly.py`)
- **Baseline:** $\hat{x}_d = \mathrm{median}$ of the same weekday over the prior 4 weeks, excluding flagged holidays.
- **Robust z:** $z_d = \frac{x_d - \hat{x}_d}{1.4826 \cdot \mathrm{MAD}(r)}$, where $r$ are residuals over the trailing 28 days.
- **Ratio-metric check:** also compute a binomial z, $z_b = \frac{\hat{p}_d - \hat{p}_0}{\sqrt{\hat{p}_0(1-\hat{p}_0)/n_d}}$, to report alongside.
- **Alert rule:** $|z_d| \ge 3$ AND $|\Delta_{rel}| \ge 1\%$.
- **Drift:** CUSUM $S_t = \max\!\left(0,\ S_{t-1} + \frac{\hat{x}_t - x_t}{\sigma} - k\right)$ with $k = 0.5$ and alarm at $h = 5$. Mirror it for upward moves.

### 6.3 Calendar check (`triage/calendar.py`)
If $d$ is a bank holiday or within ±1 day of payday, and the move falls inside the historical band for that calendar type, classify it as `CALENDAR_EXPECTED`.

### 6.4 Client/server reconciliation (`triage/reconcile.py`)
- **Gap:** $g_d = 1 - \frac{\text{activated\_client}}{\text{activated\_server}}$. Baseline gap is about 1.5%.
- **Rule:** if $g_d - \bar{g}_{28} > 3\sigma_g$ and the excess gap is concentrated (≥70% of it) in one `(platform, app_version)` segment, classify as `INSTRUMENTATION`. The headline drop is then reported as a measurement artifact.

### 6.5 Funnel log-decomposition (`decompose/funnel.py`)
With $M = \prod_{k} r_k$:
$$\Delta \ln M = \sum_k \Delta \ln r_k, \qquad \text{share}_k = \frac{\Delta \ln r_k}{\Delta \ln M}$$
Shares MUST sum to 1 within $10^{-9}$, as a property test.

### 6.6 Mix vs. rate decomposition (`decompose/mixrate.py`)
For dimension $D$ with segments $s$, weight $w_s = n_s / n$ and rate $r_s$, so $M = \sum_s w_s r_s$:
$$\Delta M = \underbrace{\sum_s \bar{w}_s \,\Delta r_s}_{\text{rate effect}} + \underbrace{\sum_s \bar{r}_s \,\Delta w_s}_{\text{mix effect}}, \quad \bar{w}_s = \tfrac{w_s^0 + w_s^1}{2},\ \bar{r}_s = \tfrac{r_s^0 + r_s^1}{2}$$
This identity is exact and MUST be property-tested. Per-segment contribution: $c_s = \bar{w}_s \Delta r_s + \bar{r}_s \Delta w_s$.

### 6.7 Localization — adapted Adtributor (`decompose/adtributor.py`)
Reference: Bhagwan et al., NSDI 2014.
- **Expected vs. actual:** for each dimension and element $e$, compare the baseline (expected) $F_e$ with the actual $A_e$.
- **Explanatory power:**
  - Additive metrics: $EP_e = \frac{A_e - F_e}{A - F}$.
  - Ratio metrics: $EP_e = c_e / \Delta M$, using §6.6.
- **Surprise:** with $p_e = F_e/F$ and $q_e = A_e/A$ (denominator shares for ratio metrics),
  $$S_e = \tfrac{1}{2}\left(p_e \log\tfrac{2p_e}{p_e+q_e} + q_e \log\tfrac{2q_e}{p_e+q_e}\right)$$
- **Selection:** within each dimension, sort elements by $S_e$ and add them while $EP_e \ge T_{eep} = 0.10$, until the cumulative EP reaches $T_{ep} = 0.67$. Rank dimensions by the total surprise of their selected elements.
- **Pair drill:** for the top 2 dimensions, compute the cross-segments (e.g. `platform × app_version`) and keep the pair if it explains at least as much with fewer users. This is a parsimony rule: prefer the smallest affected population.
- **Output:** `CandidateCause{segment_filter, explained_share, surprise, users_affected_share, ev_ids}`.

### 6.8 Decision table (`triage/classify.py`) — evaluated in order, first match wins

| Order | Condition | Class | Default action |
|---|---|---|---|
| 1 | Completeness flag or immature cohort | `DATA_PIPELINE` | Wait or re-run after backfill; no product action |
| 2 | Reconciliation flag | `INSTRUMENTATION` | Fix tracking in the named version; no rollback |
| 3 | No alert ($|z|<3$ and no CUSUM alarm) | `NO_ANOMALY` | Ignore |
| 4 | Calendar flag and inside the historical band | `CALENDAR_EXPECTED` | Ignore; annotate dashboard |
| 5 | Mix effect ≥ 60% of $\Delta M$ and every segment's $|\Delta r_s| < 2\sigma_s$ | `MIX_SHIFT` | Alert growth/marketing; no product action |
| 6 | Two or more disjoint candidates, each explaining ≥ 25% | `MULTI_CAUSE` | Escalate each owner |
| 7 | Top candidate explains ≥ 50% and covers ≤ 30% of users | `RATE_CHANGE_LOCALIZED` | Route to the owner of the segment (version → mobile, vendor → KYC ops, BIN → payments) |
| 8 | Rate effect dominates but no localized candidate | `RATE_CHANGE_BROAD` | Escalate to the product owner of the funnel step |
| 9 | Otherwise | `INCONCLUSIVE` | Abstain; list the checks that were run |

**Confidence:**
- `high`: explained share ≥ 0.80, the top dimension's surprise ≥ 1.5× the runner-up's, and a single class.
- `medium`: explained share between 0.50 and 0.80.
- `low`: anything else.

**Owner routing** comes from `dimensions.yaml` (`owner:` field per dimension).

---

## 7. Agent (`src/kf/agent`)

### 7.1 Tools (all deterministic; all return Pydantic models carrying `ev_id`s)
```
get_alert(alert_id) -> Alert
check_completeness(metric, date) -> CompletenessResult
check_calendar(date) -> CalendarResult
reconcile_client_server(metric, date) -> ReconcileResult
detect_anomaly(metric, date) -> AnomalyResult
decompose_funnel(metric, date) -> FunnelDecomp
mix_rate(metric, date, dim) -> MixRateResult
localize(metric, date, dims: list[str] | None) -> list[CandidateCause]
drill_pair(metric, date, dim_a, dim_b) -> list[CandidateCause]
search_context(start, end, query) -> list[ContextEvent]   # deploys, experiments, campaigns, vendor incidents
test_hypothesis(metric, date, segment_filter) -> HypothesisTest
classify(run_id) -> Verdict                                # decision table §6.8; must be called last
```

### 7.2 LLM responsibilities
- **Route the investigation:** choose the next tool and its arguments, using unstructured context. Example: a deploy note says "Android 5.2 ships new KYC SDK", so drill `platform × app_version` first.
- **Generate hypotheses** from context events, then confirm each with `test_hypothesis` (R7).
- **Write the memo** using placeholders only (R4, R5).
- **Budget:** at most 12 tool calls. `classify` MUST be the final call. The full trace (tool, args, result ev_ids, tokens, latency) is stored per run.

### 7.3 Deterministic baseline agent (for ablation)
A fixed traversal order: completeness → reconcile → anomaly → calendar → funnel → mix/rate on every dimension → localize → pair drill on the top 2 → classify. No LLM and no context search. The memo comes from the template.

### 7.4 Prompting
- The system prompt states R1–R7 verbatim.
- Tool results are serialized as compact JSON with `ev_id`s.
- The model is told it may *read* values in order to reason, but may only *write* them as placeholders.

---

## 8. Memo (`src/kf/memo`)

Schema → Markdown. Section order:
1. **Title:** `[CLASS] metric moved {{ev}} vs baseline on DATE`
2. **TL;DR:** one sentence.
3. **Verdict:** class, confidence, owner, recommended action (all from §6.8).
4. **What moved:** actual vs. baseline band, z, and the funnel step that moved.
5. **Where:** the top candidate segments, each with explained share and users affected.
6. **Why:** verified evidence only, citing context events by ID.
7. **Ruled out:** each check that was run and its result. This shows rigor.
8. **Unverified leads:** hypotheses the agent did not confirm.
9. **Appendix:** the evidence table (ev_id, label, value, formula) and the agent trace.

The **template memo** (no LLM) must be able to produce sections 1–5, 7 and 9 on its own. It is both the fallback and the ablation baseline.

---

## 9. Scenarios (`src/kf/inject`, `scenarios/dev`, `eval/holdout`)

### 9.1 Schema
```yaml
id: S07_ios_activation_tracking_loss
split: dev
metric: activation_rate_48h
incident_date: 2026-03-18
tier: medium                    # easy | medium | hard
injections:
  - type: drop_client_event     # see 9.2
    event: card_activated
    filter: {platform: ios, app_version: "7.3"}
    magnitude: 0.55             # fraction of client events lost
    window: {start: 2026-03-17, end: 2026-03-19}
context_events:
  - {source: deploy, ts: 2026-03-17T09:00, platform: ios, version: "7.3",
     note: "Migrated analytics SDK to v4; activation screen redesign"}
expected:
  class: INSTRUMENTATION
  root_segments: [{platform: ios, app_version: "7.3"}]
  explained_share: 0.85         # ground truth computed by the injector, not hand-typed
  action_keyword: fix_tracking
```

### 9.2 Injection types
- `rate_multiplier`: multiplies the step conversion odds for a filter.
- `traffic_mix`: adds volume to a segment at its natural conversion rate.
- `drop_client_event`: removes client events without touching the server ledger.
- `vendor_outage`: an hours-long window in which a step fails for one vendor.
- `auth_decline_spike`: a decline code spikes for a filter.
- `late_data`: truncates a partition.
- `gradual_drift`: a linear logit decline over N days.
- `calendar`: a bank-holiday effect.
- `multi`: a list of the above.
- `none`: a null scenario.

**The injector computes the ground-truth `explained_share`** by diffing the injected world against the counterfactual world generated with the same seed. Labels are never typed by hand.

### 9.3 Difficulty tiers
Measured by effect size in units of the metric's daily noise $\sigma$, and by the affected traffic share:
- **easy:** ≥ 6σ, segment ≥ 20% of traffic.
- **medium:** 3–6σ, segment 5–20%.
- **hard:** 2–3σ or segment < 5%, or a confounded dimension (country ↔ vendor), or a gradual drift.

### 9.4 Dev templates (expand to ~30 scenarios; Flash drafts the variants)

| Template | Class | Notes |
|---|---|---|
| iOS SDK client-event loss | INSTRUMENTATION | server flat |
| Android version KYC-step crash | RATE_CHANGE_LOCALIZED | deploy note is the clue |
| vendor_b outage, 9h | RATE_CHANGE_LOCALIZED | country/vendor ambiguity |
| Paid-social burst | MIX_SHIFT | Simpson's paradox: segments flat, aggregate down |
| BIN_R4 3DS failures (online) | RATE_CHANGE_LOCALIZED | card_auth_rate |
| Pre-payday code-51 rise | CALENDAR_EXPECTED | not an incident |
| Acquirer route_2 degradation | RATE_CHANGE_LOCALIZED | card_auth_rate |
| Late partition on last day | DATA_PIPELINE | completeness 0.6 |
| Immature cohort queried | DATA_PIPELINE | maturity |
| Bank-holiday dip | CALENDAR_EXPECTED | |
| Gradual 3-week drift | RATE_CHANGE_BROAD | CUSUM only |
| Version crash + paid-social burst | MULTI_CAUSE | |
| Pure noise | NO_ANOMALY | false-alarm test |
| Tiny segment (web, DE), 2.5σ | RATE_CHANGE_LOCALIZED | hard |
| Distractor deploy + real vendor issue | RATE_CHANGE_LOCALIZED | the LLM must not blame the deploy |
| Context-only disambiguation | RATE_CHANGE_LOCALIZED | two candidate segments; only a context event identifies the true one |

### 9.5 Blind holdout (~20 scenarios)
- Generated in a separate session, with a different seed and wider parameter ranges.
- **Kept OUTSIDE the repo** (e.g. `~/kf-holdout/`) until the holdout milestone in §12. Claude Code's `Read` deny rules block its file tools and `cat`/`head`, but not `grep -r` or a Python script that opens files. Physical separation is the only reliable blind.
- At the milestone, Shubham copies the files into `eval/holdout/`. From then on, `.claude/settings.json` denies `Read(./eval/holdout/**)` and `Edit(./eval/holdout/**)`, and only `kf eval --split holdout` reads them.
- **Report holdout results once. Do not tune afterwards.** Any later change resets the holdout and requires a fresh one.

---

## 10. Evaluation (`src/kf/eval`)

| Metric | Definition | Target (dev) | Holdout |
|---|---|---|---|
| Class accuracy | predicted class == expected | ≥ 85% | report as-is |
| Top-1 segment accuracy | top candidate matches any `root_segments` entry (exact dim=value match; partial credit 0.5 if one dim of a pair matches) | ≥ 80% (easy/medium) | report |
| Top-3 segment accuracy | | ≥ 90% | report |
| False-alarm rate | non-`NO_ANOMALY` on null scenarios | ≤ 5% | report |
| Explained-share error | median $|\hat{e} - e|$ | ≤ 5pp | report |
| Number-linter violations | count in final memos | **0 (hard CI gate)** | 0 |
| Memo numeric fidelity | rendered numbers == ledger values | **100% (hard gate)** | 100% |
| Cost / latency | tokens and seconds per run | report | report |

**Breakdowns:** by tier, by class (confusion matrix), and by metric.

**Ablation:** deterministic baseline agent vs. LLM agent on the same scenarios, reporting accuracy, tool calls to verdict, and accuracy on the "context-only" and "distractor deploy" subsets. Report honestly even if the LLM adds little on easy cases; the story is *where* it helps.

**Null calibration:** run 200 pure-noise days. The alert rate must fall inside the binomial 95% CI of the configured threshold's expected rate.

Outputs go to `eval/reports/{split}_{timestamp}.json` and a Markdown summary. The web app's "Evals" page reads the latest dev and holdout reports.

---

## 11. Web demo (`web/`) — the 30-second path

1. **`/` — Alert inbox:** 8 gallery incidents as cards (metric, Δ, date, class badge). The top card is the iOS tracking-loss case.
2. **`/incident/:id` — above the fold, the verdict card:** class badge, TL;DR, explained share, confidence, owner, action. Below it:
   - The metric line chart with the baseline band and the anomaly marker.
   - A waterfall: funnel step contributions, or mix vs. rate.
   - The segment table ranked by explained share.
   - **Number hover:** every number shows a tooltip with ev_id, formula and inputs.
   - The agent trace timeline (tool calls in order).
   - A "Ruled out" checklist.
3. **`/evals`:** confusion matrix, accuracy by tier, dev vs. holdout side by side, the ablation table, and a green "Linter violations: 0" gate.
4. **`/how`:** an architecture diagram (deterministic engine | ledger | LLM | linter) and the Project #1 positioning line.

**Data source:** static `public/runs/*.json` from `kf export-demo`. No runtime LLM calls on the hosted site.
**Live mode (optional, later):** `kf investigate` from the local CLI, or a separate Streamlit app where the user supplies their own key.

**Design:** clean, dense, neutral palette, one accent colour, readable on a laptop, and no lorem ipsum anywhere.

---

## 12. Build plan (9 working days at 2–3 hrs/day)

"CC" means Claude Code; "Flash" means Gemini Flash.

| Day | Deliverable | Owner | Acceptance criteria |
|---|---|---|---|
| 0 (30 min) | `PLAN.md`, repo skeleton, `pyproject`, CI, `.claude/` config | CC | CI green on an empty test; hooks fire |
| 1 | Generator + cubes + `metrics.yaml` | CC core, Flash for config/boilerplate | Seeded determinism test; base rates within ±1pp of §4; funnel-product identity test |
| 2 | Detect (completeness, anomaly, CUSUM, calendar) + reconcile | CC | Unit tests on hand-built series; 200-day null calibration passes |
| 3 | Decompose (funnel, mix/rate, Adtributor, pair drill) + decision table | CC | Hypothesis property tests (sums, bounds); Simpson's fixture classified as MIX_SHIFT |
| 4 | Injector + counterfactual ground truth + 30 dev scenarios + context corpus | CC injector, Flash scenarios/context | Every dev scenario injects and validates against the schema; labels auto-computed |
| 5 | Ledger, renderer, linter, deterministic baseline agent, template memo | CC | Deterministic agent runs all dev scenarios; linter rejects adversarial memos |
| 6 | LLM agent loop + replay cache + eval harness + ablation | CC, Flash for parametrized tests | LLM agent end-to-end on all dev scenarios; first dev report |
| 7 | Iterate on **dev only** (max 3 rounds), freeze, then the holdout run (once) | CC + Shubham | Dev targets met or gaps in `FAILURES.md`; holdout report committed unedited |
| 8 | `export-demo` + web app | CC, Flash for UI components | Web app builds; the 30-second path works |
| 9 | README, GIF, limitations, deploy | CC + Shubham | Recruiter path works in under 30 s on a cold load; Lighthouse ≥ 90 |

---

## 13. Required tests (minimum)

- `test_determinism.py`: same seed gives identical cube hashes.
- `test_metric_registry.py`: no metric formula outside the registry (grep-based test); tree product identity.
- `test_mixrate_identity.py` (Hypothesis): rate + mix == ΔM for random segment tables.
- `test_funnel_shares.py` (Hypothesis): shares sum to 1; sign consistency.
- `test_adtributor.py`: recovers a planted single-segment cause; handles zero-count segments and new segments with no baseline.
- `test_reconcile.py`: tracking loss is detected; a real drop (client and server falling together) is not flagged.
- `test_decision_table.py`: one fixture per class, plus rule-order tests.
- `test_ledger_linter.py`: rejects a stray digit, accepts allowlisted versions and dates, catches spelled-out percentages ("six percent"), and the fallback path works.
- `test_renderer_fidelity.py`: every rendered value equals its ledger value after formatting.
- `test_scenarios_dev.py` (parametrized): each dev scenario injects and runs end-to-end in deterministic mode.
- `test_agent_replay.py`: the LLM agent in replay mode reproduces the stored verdicts.
- **Coverage:** ≥ 85% on `src/kf/{decompose,detect,triage,ledger}`.

---

## 14. Working agreements for Claude Code

1. Read this spec fully, then write `PLAN.md` (milestones, open questions, risks) before writing code. Ask questions only when a choice changes the architecture.
2. Use TDD for `decompose/`, `detect/` and `triage/`: write the test, then the implementation.
3. Commit at each acceptance criterion with conventional commit messages.
4. Never relax a MUST, a threshold or a target to make a test pass. If one seems wrong, stop and explain why.
5. Never open `eval/holdout/**`. Never hard-code scenario answers or special-case scenario IDs.
6. When an eval misses a target, write the failure analysis in `eval/FAILURES.md` (scenario, what went wrong, hypothesis, fix tried). That file is interview material, not something to hide.
7. Keep LLM token use lean: compact tool JSON and a cached system prompt.
8. At the end of each session, update `PLAN.md` with what is done, what is next and any blockers.

---

## 15. Definition of done

- [ ] `uv run kf generate && uv run kf eval --split dev` reproduces the dev report from a clean clone.
- [ ] CI is green: lint, types, tests, offline eval, linter gate = 0.
- [ ] The holdout report is committed exactly once and shown unedited in the web app.
- [ ] The hosted demo is static, costs $0, and works within 30 seconds of a cold load.
- [ ] The README has the problem, a GIF, the results table (dev + holdout + ablation), the architecture, the honest limitations, and what would change with real data (e.g. warehouse adapters, dbt metrics, Slack alert integration).
