# Eval failures (dev split, deterministic agent)

Report: `eval/reports/dev_20261130T094308.json`, seed 42, 30 scenarios.
Class accuracy is **0.80** (target 0.85). Top-3 segment accuracy is **0.76** (target 0.90).
Six scenarios miss on class. Each is listed with what went wrong, a hypothesis, and what I tried.
No threshold was changed to recover any of them (SPEC §14.4).

| Scenario | Expected → predicted | Effect (σ) | Root cause of the miss |
|---|---|---|---|
| S03_android_kyc_crash_5_2 | LOCALIZED → NO_ANOMALY | 5.2 vs counterfactual | The injection is 5σ against the counterfactual, but that day's baseline sat low by chance, so the observed robust z is −2.96 (threshold 3). This is sampling noise, not a logic error. |
| S05_vendor_b_outage_9h | LOCALIZED → NO_ANOMALY | 2.7 | A 9-hour outage of a vendor that serves 30% of users moves the daily metric by less than 3σ. The tier is `hard` by label and by computation, so the miss is expected at a daily grain. |
| S06_vendor_b_outage_14h | LOCALIZED → BROAD | 5.5 | vendor_b (DE+FR) is 20% + 10% = **30.0%** of signups by construction, and rule 7 requires ≤ 30%. On this day vendor_b was 30.1% of users, so the rule fell through to BROAD. The same boundary decides S29 (29.0%, correct) by luck. Hypothesis: rule 7's users threshold collides with the spec's country mix. Fix proposed but **not applied** (it is a threshold change): measure users-affected on the funnel step that moved, or set the threshold at 0.35. **Decision (2026-11-30): keep 0.30 for now**; S06 stays a documented miss. |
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

## Scan-first demo (fintech-demo, season fintech_q1_2026)

Report: `eval/reports/demo_fintech-demo.md`. All 8 planted incidents are detected and correctly classified. The 2 misses are natural calendar days:

| Incident | Expected → predicted | Root cause |
|---|---|---|
| S20_bank_holiday_ie_feb | CALENDAR → LOCALIZED (IE) | Same as dev: the first IE holiday in the window, with no prior instance to build a band from. |
| S19_bank_holiday_ie_mar | CALENDAR → NO_ANOMALY (not detected) | z = −2.7 here vs. an alert in the single-incident dev world. The trailing 28 days contain 5 planted incidents (S24 at −11σ, S30, S04, S07…), which widen the MAD σ, so the holiday dip falls below 3σ. Calling an undetected holiday "no anomaly" is arguably harmless, but it is counted as a miss. |

New alerts outside the key: 3 pre-payday days (Feb 25, Feb 28 and Mar 29), all classified CALENDAR_EXPECTED, which is correct because the pre-payday effect spans 5 days while the key lists 1. One false alarm: card_auth_rate on Feb 21, a CUSUM onset at z = −1.8 after the route_2 incident, classified RATE_CHANGE_BROAD. In addition, 24 days show CUSUM still above h from an earlier alarm; scan tags these `cusum_ongoing` and does not re-investigate them.

Found while building the demo: the number linter split `payday+1` at `+` and flagged a bare `1` (none of the 30 dev worlds produced a post-payday key). Fixed by treating `+` as a token character, with a test first. A signed number that is not allowlisted, such as `+5`, is still a violation.

## Real data: IEEE-CIS fraud_rate (2026-12-03, not scored)

`kf scan ieee-cis` on the Kaggle train split (590,540 transactions, 2017-12-01 to 2018-05-31 under the assumed date anchor) raised 9 alert days; 32 ongoing-CUSUM days were hidden. There is no answer key, so nothing here is a scored miss, but three calls look wrong on inspection:

| Date | Class | Why it is suspect |
|---|---|---|
| 2017-12-31 | DATA_PIPELINE | Transactions at 0.82 and identity at 0.49 of the trailing same-weekday median. On New Year's Eve that is almost certainly real seasonal volume, not a missing partition. The dataset has no holiday calendar, and the completeness check assumes stable volume. |
| 2018-01-09 | DATA_PIPELINE | Same cause: early-January volume compared with a December holiday-season baseline (completeness 0.76 and 0.31). |
| 2018-04-29 | DATA_PIPELINE | Identity completeness 0.81 with transactions at 1.00. The share of transactions with identity rows varies naturally, so a dip in it is not evidence of a lost load. |

Other observations:
- The strongest alert, 2018-03-02 (z = −3.2, RATE_CHANGE_BROAD), coincides with transaction volume at 1.83× the baseline. A low-fraud traffic surge is the likely story; the mix/rate split put it all in rate on card_network.
- Explained shares above 100% (e.g. 222% on 2018-03-13) appear when the total move is near zero (z = −0.3), which is a CUSUM-onset alert with little to explain.

Not changed: completeness and calendar thresholds stay as they are. The fix is data, not tuning: supply `context/holidays.csv` for the dataset, and on real data treat a volume dip as DATA_PIPELINE only with a load log (`pipeline_loads`) that shows a late or partial partition.

## Public data: Sparkov and PaySim (2026-12-03, not scored)

**Sparkov** (`card_fraud_rate`, fraudTrain.csv, 2019-01-01 to 2020-06-21): 31 alert days (15 z-rule, 16 CUSUM onset; 60 ongoing-CUSUM days hidden). The classes were 17 RATE_CHANGE_BROAD, 5 RATE_CHANGE_LOCALIZED, 6 DATA_PIPELINE, 2 MIX_SHIFT and 1 MULTI_CAUSE.
- The 6 DATA_PIPELINE calls (2019-09-04, -07, -10, -11, 2020-01-13, -17) are the IEEE-CIS false positive again. Volume falls about 50% after the Labor Day weekend and after the December peak (e.g. 2020-01-13: completeness 0.40 against a holiday-season baseline). There is no load log, so a real volume dip reads as a lost partition.
- Daily fraud counts are 0 to 41 on about 1,300 to 6,000 transactions, so the rate is dominated by Poisson noise and per-card sprees. Zero-fraud days show as −100%, and the robust z fires on them. BROAD is the right answer for a generator that has no segment-level fraud effect, but most of these alerts are not actionable.
- Explained shares far above 100% (1514.5% on 2019-10-01) again appear only when the total move is small relative to segment moves.

**PaySim** (`paysim_fraud_rate`, 31 days): only 2026-01-29 to 01-31 are scannable (14 residuals plus a 4-week same-weekday baseline). Both alerts (01-30 at z = +3.0 and 01-31 at z = +118) are DATA_PIPELINE. That is correct for the data: the simulator's legitimate volume collapses from about 400k a day to under 60k after day 17 while fraud stays near 260 a day, and on day 31 all 282 transactions are fraud. A 31-day series is too short for a weekly baseline, so PaySim is a weak fit for this engine.

Not changed: no threshold was moved for any public dataset.
