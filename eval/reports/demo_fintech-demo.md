# KPI Forensics demo: fintech-demo

synthetic warehouse export, season fintech_q1_2026, seed 42. The engine scanned every day by itself; the answer key was used only to score what it found.

- Incidents in the answer key: **14**
- Detected (an alert on an affected day): **13/14**
- Class correct on the incident day: **12/14**
- Top-1 segment score (incidents with a known segment): **1.0**
- Alert days per metric: {'activation_rate_48h': 27, 'card_auth_rate': 20}
- New alert days outside the answer key: **4** (plus 24 days where CUSUM was still above h from an earlier alarm)
- Investigations run: 21; linter violations: 0; memo fidelity: True

| Incident | Origin | Date | Detected | Expected | Predicted | Top segment |
|---|---|---|---|---|---|---|
| S01_ios_sdk_loss_7_3 | planted | 2026-02-15 | yes | INSTRUMENTATION | ✓ INSTRUMENTATION | platform=ios × app_version=7.3 |
| S14_route2_degradation_small | planted | 2026-02-17 | yes | RATE_CHANGE_LOCALIZED | ✓ RATE_CHANGE_LOCALIZED | acquirer_route=route_2 |
| S24_crash_plus_vendor | planted | 2026-02-28 | yes | MULTI_CAUSE | ✓ MULTI_CAUSE | kyc_vendor=vendor_b |
| S09_bin4_3ds_failure | planted | 2026-03-05 | yes | RATE_CHANGE_LOCALIZED | ✓ RATE_CHANGE_LOCALIZED | bin_range=BIN_R4 × three_ds=y |
| S30_context_only_web_kyc_upload | planted | 2026-03-06 | yes | RATE_CHANGE_LOCALIZED | ✓ RATE_CHANGE_LOCALIZED | platform=web |
| S04_android_kyc_crash_5_4 | planted | 2026-03-08 | yes | RATE_CHANGE_LOCALIZED | ✓ RATE_CHANGE_LOCALIZED | app_version=5.4 |
| S07_paid_social_burst_uk | planted | 2026-03-12 | yes | MIX_SHIFT | ✓ MIX_SHIFT | channel=paid_social |
| S15_late_partition_client_events | planted | 2026-03-24 | yes | DATA_PIPELINE | ✓ DATA_PIPELINE | — |
| S20_bank_holiday_ie_feb | natural | 2026-02-02 | yes | CALENDAR_EXPECTED | ✗ RATE_CHANGE_LOCALIZED | country=IE |
| S12_prepayday_51_feb | natural | 2026-02-26 | yes | CALENDAR_EXPECTED | ✓ CALENDAR_EXPECTED | — |
| S19_bank_holiday_ie_mar | natural | 2026-03-17 | no | CALENDAR_EXPECTED | ✗ NO_ANOMALY | — |
| S11_prepayday_51_mar | natural | 2026-03-30 | yes | CALENDAR_EXPECTED | ✓ CALENDAR_EXPECTED | — |
| S18_immature_cohort_apr3 | natural | 2026-04-03 | yes | DATA_PIPELINE | ✓ DATA_PIPELINE | — |
| S17_immature_cohort_apr4 | natural | 2026-04-04 | yes | DATA_PIPELINE | ✓ DATA_PIPELINE | — |

## New alerts outside the answer key

Pre-payday declines span several days, so a CALENDAR_EXPECTED verdict here is usually right even though the key lists one date per payday.

| Metric | Date | Kind | z | Engine verdict |
|---|---|---|---|---|
| card_auth_rate | 2026-02-21 | cusum_onset | -1.81 | RATE_CHANGE_BROAD |
| card_auth_rate | 2026-02-25 | z | -5.52 | CALENDAR_EXPECTED |
| card_auth_rate | 2026-02-28 | cusum_onset | -0.83 | CALENDAR_EXPECTED |
| card_auth_rate | 2026-03-29 | z | -4.66 | CALENDAR_EXPECTED |
