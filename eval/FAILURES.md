# Eval failures (dev split, deterministic agent)

Report: `eval/reports/dev_20261130T094308.json`, seed 42, 30 scenarios.
Class accuracy is **0.80** (target 0.85). Top-3 segment accuracy is **0.76** (target 0.90).
Six scenarios miss on class. Each is listed with what went wrong, a hypothesis, and what I tried.
No threshold was changed to recover any of them (SPEC §14.4).

| Scenario | Expected → predicted | Effect (σ) | Root cause of the miss |
|---|---|---|---|
| S03_android_kyc_crash_5_2 | LOCALIZED → NO_ANOMALY | 5.2 vs counterfactual | The injection is 5σ against the counterfactual, but that day's baseline sat low by chance, so the observed robust z is −2.96 (threshold 3). This is sampling noise, not a logic error. |
| S05_vendor_b_outage_9h | LOCALIZED → NO_ANOMALY | 2.7 | A 9-hour outage of a vendor that serves 30% of users moves the daily metric by less than 3σ. The tier is `hard` by label and by computation, so the miss is expected at a daily grain. |
| S06_vendor_b_outage_14h | LOCALIZED → BROAD | 5.5 | vendor_b (DE+FR) is 20% + 10% = **30.0%** of signups by construction, and rule 7 requires ≤ 30%. On this day vendor_b was 30.1% of users, so the rule fell through to BROAD. The same boundary decides S29 (29.0%, correct) by luck. Hypothesis: rule 7's users threshold collides with the spec's country mix. Fix proposed but **not applied** (it is a threshold change): measure users-affected on the funnel step that moved, or set the threshold at 0.35. Needs Shubham's call. |
| S08_paid_social_burst_all | MIX_SHIFT → NO_ANOMALY | 3.1 | The mix effect is bounded: paid_social converts about 11pp below average, so even quadrupled traffic moves the aggregate only about 3σ. The realized z was below 3. This is a medium scenario at the floor of detectability. |
| S20_bank_holiday_ie_feb | CALENDAR → LOCALIZED (IE) | 3.6 | 2026-02-02 is the first IE bank holiday in the data window, so there is no prior instance from which to build a historical band. Without one, the engine correctly declines to call it "expected" and localizes to IE. Real fix: seed the calendar band from prior years, which needs more history than the 90-day world has. |
| S28_tiny_segment_web_de | LOCALIZED → NO_ANOMALY | 0.4 | web × DE is 1.7% of signups. Even a total KYC failure there moves activation by about 1σ (σ ≈ 3.7% relative at 2,200 signups/day). The spec template asks for 2.5σ, which is infeasible at this traffic share and noise level. Kept as a documented detection floor rather than rewritten to pass. |

## Top-3 segment accuracy (0.76)
The score averages over scenarios that have expected root segments (n=17). The four misses above that predict NO_ANOMALY have no candidates, so they score 0 on top-1 and top-3, and they account for most of the gap. S10 (BIN_R2 × 3DS) scores 0.5: the engine's top candidate is `three_ds=y`. The pair drill only crosses the top 2 dimensions (three_ds, txn_type), and BIN_R2 ranked third.

## What I changed during dev iteration (design, not thresholds)
1. Surprise for ratio metrics now includes failure counts (den − num). Without them, a 5pp approval drop on route_2 was invisible next to noise in bin_range (S14).
2. New app versions are forecast from their platform's baseline (structural dims). This replaced a near-empty version baseline that made every new release look like a mix shift (S04, S23).
3. MIX_SHIFT gained a joint flatness test: the aggregate rate effect must be < 2σ. The per-segment test alone could not see a crash spread over 5 channels (S23).
4. The pair drill keeps a pair only if it explains as much as each single element it refines (S23, where crossing paid_social × 5.5 merged two causes).
5. Scenario magnitudes were set so that each computed tier (§9.3) matches its label, except where the template itself is infeasible (S28).

## LLM agent
Not evaluated: the build environment has no API key, so the ablation's LLM column is empty. Running it requires `ANTHROPIC_API_KEY` (or `GEMINI_API_KEY`) plus `KF_CHEAP_MODEL`: `uv run kf eval --split dev --agent both --record`.
