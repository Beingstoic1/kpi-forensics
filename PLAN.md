# PLAN.md — KPI Forensics

## Product in 5 lines
1. When a fintech KPI moves, KPI Forensics answers: is it real, what kind of change, where, what to do.
2. A deterministic engine (completeness, anomaly, calendar, reconciliation, decomposition, Adtributor) computes every number.
3. Every number is registered in an evidence ledger; the LLM may only route tools and write `{{ev:NNNN}}` placeholders.
4. A number linter hard-gates LLM prose; verdicts come from a fixed decision table, never the LLM.
5. An eval suite on injected incidents (counterfactual ground truth) measures accuracy, with a blind holdout.

## Milestones (SPEC §12)
| Day | Deliverable | Status |
|---|---|---|
| 0 | skeleton, pyproject, CI, .claude config | done |
| 1 | generator + cubes + metrics.yaml | done |
| 2 | detect + reconcile + null calibration | done |
| 3 | decompose + Adtributor + decision table | done |
| 4 | injector + counterfactual truth + 30 dev scenarios + context corpus | done |
| 5 | ledger, renderer, linter, deterministic agent, template memo | done |
| 6 | LLM agent loop + replay cache + eval harness + ablation | done (LLM runs need an API key) |
| 7 | dev iteration, freeze, holdout run | BLOCKED: holdout lives outside repo (Shubham) |
| 8 | export-demo + web app | done |
| 9 | README, deploy | README done; deploy needs Shubham's Vercel login |

## Ambiguities / contradictions and resolutions
1. **Completeness on raw signup counts** would flag ~4% of normal days (signup noise σ=5% vs a 0.90 threshold). Resolution: completeness is checked on the partitions each metric lists under `sources:` in metrics.yaml (client_events, card_status_changes, auth_txns). Those partitions carry background rows from the active user base, so their day-to-day noise is ~1% and a truncated load stands out.
2. **Calendar window (±1 day) vs the §4.4 pre-payday code-51 rise (5 days).** Resolution: the payday calendar type covers payday−5 … payday+1 (`engine.yaml: calendar.pre_payday_days`). The historical band = [min, max] of prior same-offset moves ± 3σ.
3. **Calendar relevance per metric.** Bank holidays affect onboarding; payday affects card auth. `metrics.yaml: calendar:` lists the relevant types; baselines and residuals exclude those days.
4. **Adtributor surprise for ratio metrics** with denominator shares alone cannot see a rate change. Resolution (as in Bhagwan et al. for derived measures): S_e sums the JS terms of all fundamental counts: successes, failures (den − num) and the denominator. Failures matter for high-rate metrics such as card auth (≈0.94), where success shares barely move.
5. **Per-segment mix contribution** `r̄_s Δw_s` credits the growing low-rate segment with a *positive* contribution. Resolution: per-segment attribution uses the centred form `(r̄_s − M̄) Δw_s`; totals are identical because ΣΔw_s = 0 (property-tested).
6. **Parsimony across correlated dims** (country ↔ kyc_vendor). Total surprise is sub-additive, so the finer split {DE, FR} always beats {vendor_b}. Resolution: `dimensions.yaml: hierarchies`; a selected set of children that covers a whole parent collapses to the parent.
7. **"Disjoint candidates" (rule 6)** is undefined. Resolution: iterative explain-away. Neutralise the top candidate (reset its cells to baseline rate and share), re-localise the residual; a second cause counts if the residual is ≥2σ, it explains ≥25% of ΔM, and both causes have lift (share ÷ baseline users) ≥ 1.5.
8. **"Rate effect dominates" (rule 8)** = rate/ΔM ≥ 0.5 in every dimension.
9. **Pair drill "at least as much"** uses a 0.05 tolerance on explained share, otherwise sampling noise decides. The pair must explain at least as much as the top candidate *and* as each single element it refines; a pair that crosses two separate causes explains less than either alone.
10. **Decomposition baseline** = pooled counts of the same baseline days used for the anomaly median (needed for exact additive identities).
11. **Spec version list** (ios 7.1–7.5) vs a 14-day cadence over 90 days: the generator ships ios 7.0–7.6, android 5.0–5.6 (generator.yaml).
12. **Auth volume** is driven by the *base* world's activations so funnel injections never perturb auth random draws (exact counterfactuals).
13. **Base campaigns** are not in the base world (m_campaign = 1); campaign volume enters only through `traffic_mix` injections. The marketing calendar is context.
14. **Pre-payday code-51 rise** applies to all countries (EU payday also falls at month end); payday volume ×1.4 is UK only.
15. **Bank-holiday effect**: the local KYC manual-review queue is closed, adding 40h of KYC lag for that country's cohort, which pushes activations past 48h.
17. **Structural dims (app_version).** Release rollouts move version shares by design, so (a) a version's expected rate is its platform's baseline rate and its expected volume is the platform's baseline volume split by today's version shares, and (b) app_version is not eligible for MIX_SHIFT or for rule 8's rate-share test (`mix_eligible: false`).
18. **MIX_SHIFT flatness** adds a joint test to the per-segment one: the dimension's aggregate rate effect must also be < 2σ of the metric. The per-segment test alone lacks power when a rate change is spread over many segments.
16. **No LLM API key in the build environment.** The LLM agent, Anthropic/Gemini clients and replay cache are implemented and tested with a scripted test double. Recorded LLM runs and the ablation's LLM column need `ANTHROPIC_API_KEY` or `GEMINI_API_KEY` (`uv run kf eval --split dev --agent llm`).

## Top risks and de-risking
1. Non-trivial scenarios: tiers are computed from effect size (σ units) and traffic share by the injector and compared with the YAML label.
2. Adtributor on ratio metrics: numerator+denominator surprise and centred contributions (above), with tests.
3. Counterfactual truth: common random numbers (per-user uniforms, per-day thinning streams), so the injected and counterfactual worlds differ only where an injection acts.
4. Fast Stop-hook suite: slow tests (generator end-to-end, calibration, scenarios) are marked `slow`.
5. Linter false positives: an allowlist from categorical tool outputs (versions, dates, BIN labels, codes, IDs).

## Session log
- Session 1: Days 0–6 and 8 built: engine, agent, 30 dev scenarios, eval, calibration, web demo (inbox / incident / evals / how), README, CI. Dev deterministic eval: class accuracy 0.80 (target 0.85, MISS) and top-3 0.76 (target 0.90, MISS); the other targets are met. Misses are in eval/FAILURES.md. Rule-7 users-share threshold stays at 0.30 (decided 2026-11-30; S06 remains a documented miss). Next: Shubham supplies the holdout and an API key for the recorded LLM runs, and deploys web/ to Vercel. Blockers: holdout files, API key, Vercel login.
- Session 2: Added the IEEE-CIS (Kaggle) adapter: `kf ingest` / `kf scan` / `kf analyze`, metric `fraud_rate`, engine reads any DataSource (synthetic World or ingested Dataset). Tested on a schema-identical fixture with a planted spike. Real files not yet downloaded (needs Shubham's Kaggle login and rules acceptance).
- Session 3: `kf demo`, a scan-first run on a generated raw warehouse export (fintech-demo, 8 planted + 6 natural incidents; 13/14 detected, 12/14 classified; misses in eval/FAILURES.md). Generic config-driven adapter for public datasets (config/datasets/, PaySim and Sparkov mappings), `kf datasets`, scripts/run_all.sh. Linter fix: `+` is now a token character (payday+1).
