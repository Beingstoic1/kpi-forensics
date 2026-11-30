"""Author the dev scenario YAMLs (stands in for the Flash F1 prompt). expected.explained_share is
always null: the injector computes it. Output is committed under scenarios/dev/."""

from __future__ import annotations

from pathlib import Path

import yaml

OUT = Path(__file__).resolve().parents[1] / "scenarios/dev"
A, C = "activation_rate_48h", "card_auth_rate"


def dep(ts, pf, ver, note):
    return {"source": "deploy", "ts": ts, "platform": pf, "version": ver, "note": note}


def cmp_(ts, ch, country, note):
    return {"source": "campaign", "ts": ts, "channel": ch, "country": country, "note": note}


def vnd(ts, vendor, note):
    return {"source": "vendor_incident", "ts": ts, "vendor": vendor, "note": note}


def exp_(ts, note):
    return {"source": "experiment", "ts": ts, "note": note}


S = []


def add(id_, tmpl, metric, d, tier, injections, ctx, cls, roots, kw):
    S.append(
        {
            "id": id_,
            "split": "dev",
            "template": tmpl,
            "metric": metric,
            "incident_date": d,
            "tier": tier,
            "injections": injections,
            "context_events": ctx,
            "expected": {
                "class": cls,
                "root_segments": roots,
                "explained_share": None,
                "action_keyword": kw,
            },
        }
    )


W = lambda s, e: {"start": s, "end": e}  # noqa: E731

add(
    "S01_ios_sdk_loss_7_3",
    "ios_sdk_client_event_loss",
    A,
    "2026-02-15",
    "medium",
    [
        {
            "type": "drop_client_event",
            "event": "card_activated",
            "filter": {"platform": "ios", "app_version": "7.3"},
            "magnitude": 0.6,
            "window": W("2026-02-14", "2026-02-16"),
        }
    ],
    [
        dep("2026-02-10T09:00", "ios", "7.3", "Analytics SDK 3.9 to 4.0; onboarding copy refresh"),
        exp_("2026-02-09T00:00", "Weekly spending digest push experiment at 30%"),
    ],
    "INSTRUMENTATION",
    [{"platform": "ios", "app_version": "7.3"}],
    "fix_tracking",
)
add(
    "S02_ios_sdk_loss_7_5",
    "ios_sdk_client_event_loss",
    A,
    "2026-03-18",
    "easy",
    [
        {
            "type": "drop_client_event",
            "event": "card_activated",
            "filter": {"platform": "ios", "app_version": "7.5"},
            "magnitude": 0.5,
            "window": W("2026-03-18", "2026-03-19"),
        }
    ],
    [
        dep("2026-03-10T09:00", "ios", "7.5", "Savings pots redesign; analytics SDK 4.0.2 patch"),
        dep(
            "2026-03-17T09:00",
            "android",
            "5.5",
            "Biometric login on Android 15; KYC selfie capture tweaks",
        ),
    ],
    "INSTRUMENTATION",
    [{"platform": "ios", "app_version": "7.5"}],
    "fix_tracking",
)
add(
    "S03_android_kyc_crash_5_2",
    "android_version_kyc_crash",
    A,
    "2026-02-07",
    "medium",
    [
        {
            "type": "rate_multiplier",
            "step": "kyc_submitted",
            "filter": {"platform": "android", "app_version": "5.2"},
            "magnitude": 0.1,
            "window": W("2026-02-07", "2026-02-08"),
        }
    ],
    [
        dep(
            "2026-02-03T09:00",
            "android",
            "5.2",
            "New KYC SDK (document capture v2); camera permission prompt moved",
        )
    ],
    "RATE_CHANGE_LOCALIZED",
    [{"platform": "android", "app_version": "5.2"}],
    "rollback_or_hotfix",
)
add(
    "S04_android_kyc_crash_5_4",
    "android_version_kyc_crash",
    A,
    "2026-03-08",
    "medium",
    [
        {
            "type": "rate_multiplier",
            "step": "kyc_passed",
            "filter": {"platform": "android", "app_version": "5.4"},
            "magnitude": 0.05,
            "window": W("2026-03-07", "2026-03-09"),
        }
    ],
    [
        dep(
            "2026-03-03T09:00",
            "android",
            "5.4",
            "Card order flow: delivery address autocomplete; crash fix on Pixel 8",
        ),
        cmp_("2026-03-02T00:00", "paid_social", "FR", "FR launch retargeting, GBP 2k/day"),
    ],
    "RATE_CHANGE_LOCALIZED",
    [{"platform": "android", "app_version": "5.4"}],
    "rollback_or_hotfix",
)
add(
    "S05_vendor_b_outage_9h",
    "vendor_b_outage",
    A,
    "2026-02-25",
    "hard",
    [
        {
            "type": "vendor_outage",
            "vendor": "vendor_b",
            "step": "kyc_passed",
            "window": W("2026-02-25T08:00", "2026-02-25T17:00"),
        }
    ],
    [
        vnd(
            "2026-02-25T08:05",
            "vendor_b",
            "Document verification API returning 503 for a subset of requests",
        ),
        dep(
            "2026-02-24T09:00",
            "ios",
            "7.4",
            "Card order flow: delivery address autocomplete; minor accessibility fixes",
        ),
    ],
    "RATE_CHANGE_LOCALIZED",
    [{"kyc_vendor": "vendor_b"}],
    "escalate_vendor",
)
add(
    "S06_vendor_b_outage_14h",
    "vendor_b_outage",
    A,
    "2026-03-12",
    "hard",
    [
        {
            "type": "vendor_outage",
            "vendor": "vendor_b",
            "step": "kyc_passed",
            "window": W("2026-03-12T06:00", "2026-03-12T20:00"),
        }
    ],
    [
        vnd("2026-03-12T06:10", "vendor_b", "Degraded performance: identity checks queued"),
        cmp_("2026-03-09T00:00", "paid_social", "UK", "Creator burst: student segment"),
    ],
    "RATE_CHANGE_LOCALIZED",
    [{"kyc_vendor": "vendor_b"}],
    "escalate_vendor",
)
add(
    "S07_paid_social_burst_uk",
    "paid_social_burst",
    A,
    "2026-03-12",
    "medium",
    [
        {
            "type": "traffic_mix",
            "filter": {"channel": "paid_social", "country": "UK"},
            "magnitude": 1.6,
            "window": W("2026-03-12", "2026-03-12"),
        }
    ],
    [
        cmp_(
            "2026-03-09T00:00",
            "paid_social",
            "UK",
            "Creator burst: student segment, TikTok + Reels, GBP 22k/day",
        ),
        dep("2026-03-10T09:00", "ios", "7.5", "Savings pots redesign; analytics SDK 4.0.2 patch"),
    ],
    "MIX_SHIFT",
    [{"channel": "paid_social"}],
    "alert_growth",
)
add(
    "S08_paid_social_burst_all",
    "paid_social_burst",
    A,
    "2026-02-19",
    "medium",
    [
        {
            "type": "traffic_mix",
            "filter": {"channel": "paid_social"},
            "magnitude": 3.0,
            "window": W("2026-02-19", "2026-02-19"),
        }
    ],
    [
        cmp_(
            "2026-02-16T00:00",
            "paid_social",
            "ALL",
            "Spring creator burst, lookalike audiences, GBP 18k/day",
        )
    ],
    "MIX_SHIFT",
    [{"channel": "paid_social"}],
    "alert_growth",
)
add(
    "S09_bin4_3ds_failure",
    "bin_3ds_failure",
    C,
    "2026-03-05",
    "medium",
    [
        {
            "type": "auth_decline_spike",
            "code": "05",
            "filter": {"bin_range": "BIN_R4", "txn_type": "online", "three_ds": "y"},
            "magnitude": 0.5,
            "window": W("2026-03-05", "2026-03-05"),
        }
    ],
    [
        exp_("2026-03-02T00:00", "Round-ups default on, 20% allocation"),
        dep("2026-03-03T09:00", "android", "5.4", "Card order flow: delivery address autocomplete"),
    ],
    "RATE_CHANGE_LOCALIZED",
    [{"bin_range": "BIN_R4", "three_ds": "y"}, {"bin_range": "BIN_R4", "txn_type": "online"}],
    "escalate_issuer",
)
add(
    "S10_bin2_3ds_failure",
    "bin_3ds_failure",
    C,
    "2026-02-12",
    "medium",
    [
        {
            "type": "auth_decline_spike",
            "code": "05",
            "filter": {"bin_range": "BIN_R2", "txn_type": "online", "three_ds": "y"},
            "magnitude": 0.3,
            "window": W("2026-02-12", "2026-02-12"),
        }
    ],
    [vnd("2026-02-11T21:00", "card_processor", "Settlement report generation delayed")],
    "RATE_CHANGE_LOCALIZED",
    [{"bin_range": "BIN_R2", "three_ds": "y"}, {"bin_range": "BIN_R2", "txn_type": "online"}],
    "escalate_issuer",
)
add(
    "S11_prepayday_51_mar",
    "pre_payday_51",
    C,
    "2026-03-30",
    "easy",
    [{"type": "calendar", "date": "2026-03-30"}],
    [exp_("2026-03-30T00:00", "Online payments toggle in card settings, 50%")],
    "CALENDAR_EXPECTED",
    [],
    "ignore",
)
add(
    "S12_prepayday_51_feb",
    "pre_payday_51",
    C,
    "2026-02-26",
    "medium",
    [{"type": "calendar", "date": "2026-02-26"}],
    [],
    "CALENDAR_EXPECTED",
    [],
    "ignore",
)
add(
    "S13_route2_degradation",
    "acquirer_route_degradation",
    C,
    "2026-03-19",
    "easy",
    [
        {
            "type": "auth_decline_spike",
            "code": "91",
            "filter": {"acquirer_route": "route_2"},
            "magnitude": 0.07,
            "window": W("2026-03-19", "2026-03-19"),
        }
    ],
    [exp_("2026-03-09T00:00", "3DS frictionless flag on low-value online txns, 5%")],
    "RATE_CHANGE_LOCALIZED",
    [{"acquirer_route": "route_2"}],
    "escalate_vendor",
)
add(
    "S14_route2_degradation_small",
    "acquirer_route_degradation",
    C,
    "2026-02-17",
    "medium",
    [
        {
            "type": "auth_decline_spike",
            "code": "91",
            "filter": {"acquirer_route": "route_2"},
            "magnitude": 0.05,
            "window": W("2026-02-17", "2026-02-17"),
        }
    ],
    [dep("2026-02-17T09:00", "android", "5.3", "Referral screen redesign; Kotlin 2.1 migration")],
    "RATE_CHANGE_LOCALIZED",
    [{"acquirer_route": "route_2"}],
    "escalate_vendor",
)
add(
    "S15_late_partition_client_events",
    "late_partition",
    A,
    "2026-03-24",
    "easy",
    [{"type": "late_data", "source": "client_events", "date": "2026-03-24", "completeness": 0.6}],
    [dep("2026-03-24T09:00", "ios", "7.6", "Push notification preferences; dark mode polish")],
    "DATA_PIPELINE",
    [],
    "wait_backfill",
)
add(
    "S16_late_partition_auth",
    "late_partition",
    C,
    "2026-03-13",
    "easy",
    [{"type": "late_data", "source": "auth_txns", "date": "2026-03-13", "completeness": 0.55}],
    [],
    "DATA_PIPELINE",
    [],
    "wait_backfill",
)
add(
    "S17_immature_cohort_apr4",
    "immature_cohort",
    A,
    "2026-04-04",
    "easy",
    [{"type": "none"}],
    [],
    "DATA_PIPELINE",
    [],
    "wait_backfill",
)
add(
    "S18_immature_cohort_apr3",
    "immature_cohort",
    A,
    "2026-04-03",
    "easy",
    [{"type": "none"}],
    [dep("2026-03-31T09:00", "android", "5.6", "Savings pots redesign")],
    "DATA_PIPELINE",
    [],
    "wait_backfill",
)
add(
    "S19_bank_holiday_ie_mar",
    "bank_holiday_dip",
    A,
    "2026-03-17",
    "medium",
    [{"type": "calendar", "date": "2026-03-17"}],
    [
        dep(
            "2026-03-17T09:00",
            "android",
            "5.5",
            "Biometric login on Android 15; KYC selfie capture tweaks",
        )
    ],
    "CALENDAR_EXPECTED",
    [],
    "ignore",
)
add(
    "S20_bank_holiday_ie_feb",
    "bank_holiday_dip",
    A,
    "2026-02-02",
    "hard",
    [{"type": "calendar", "date": "2026-02-02"}],
    [exp_("2026-02-02T00:00", "KYC intro screen experiment at 10%")],
    "CALENDAR_EXPECTED",
    [],
    "ignore",
)
add(
    "S21_gradual_drift_kyc_passed",
    "gradual_drift",
    A,
    "2026-03-23",
    "hard",
    [
        {
            "type": "gradual_drift",
            "step": "kyc_passed",
            "start": "2026-03-02",
            "days": 21,
            "total_logit": -0.7,
        }
    ],
    [exp_("2026-03-02T00:00", "Referral reward GBP 20 vs GBP 10, 50%")],
    "RATE_CHANGE_BROAD",
    [],
    "escalate_product_owner",
)
add(
    "S22_gradual_drift_kyc_submitted",
    "gradual_drift",
    A,
    "2026-03-09",
    "hard",
    [
        {
            "type": "gradual_drift",
            "step": "kyc_submitted",
            "start": "2026-02-16",
            "days": 21,
            "total_logit": -0.6,
        }
    ],
    [dep("2026-02-17T09:00", "android", "5.3", "Referral screen redesign; Kotlin 2.1 migration")],
    "RATE_CHANGE_BROAD",
    [],
    "escalate_product_owner",
)
add(
    "S23_crash_plus_paid_social",
    "crash_plus_burst",
    A,
    "2026-03-21",
    "medium",
    [
        {
            "type": "multi",
            "injections": [
                {
                    "type": "rate_multiplier",
                    "step": "kyc_submitted",
                    "filter": {"platform": "android", "app_version": "5.5"},
                    "magnitude": 0.05,
                    "window": W("2026-03-21", "2026-03-21"),
                },
                {
                    "type": "traffic_mix",
                    "filter": {"channel": "paid_social"},
                    "magnitude": 1.5,
                    "window": W("2026-03-21", "2026-03-21"),
                },
            ],
        }
    ],
    [
        dep(
            "2026-03-17T09:00",
            "android",
            "5.5",
            "Biometric login on Android 15; KYC selfie capture tweaks",
        ),
        cmp_("2026-03-18T00:00", "paid_social", "ALL", "Easter travel burst, broad lookalikes"),
    ],
    "MULTI_CAUSE",
    [{"platform": "android", "app_version": "5.5"}, {"channel": "paid_social"}],
    "escalate_owners",
)
add(
    "S24_crash_plus_vendor",
    "crash_plus_burst",
    A,
    "2026-02-28",
    "hard",
    [
        {
            "type": "multi",
            "injections": [
                {
                    "type": "rate_multiplier",
                    "step": "card_ordered",
                    "filter": {"platform": "ios", "app_version": "7.4"},
                    "magnitude": 0.15,
                    "window": W("2026-02-28", "2026-02-28"),
                },
                {
                    "type": "vendor_outage",
                    "vendor": "vendor_b",
                    "step": "kyc_passed",
                    "window": W("2026-02-28T00:00", "2026-02-28T23:00"),
                },
            ],
        }
    ],
    [
        dep("2026-02-24T09:00", "ios", "7.4", "Card order flow: delivery address autocomplete"),
        vnd("2026-02-28T00:10", "vendor_b", "Identity checks failing for DE and FR customers"),
    ],
    "MULTI_CAUSE",
    [{"platform": "ios", "app_version": "7.4"}, {"kyc_vendor": "vendor_b"}],
    "escalate_owners",
)
add(
    "S25_pure_noise_activation",
    "pure_noise",
    A,
    "2026-02-18",
    "hard",
    [{"type": "none"}],
    [dep("2026-02-17T09:00", "android", "5.3", "Referral screen redesign; Kotlin 2.1 migration")],
    "NO_ANOMALY",
    [],
    "ignore",
)
add(
    "S26_pure_noise_auth",
    "pure_noise",
    C,
    "2026-03-11",
    "hard",
    [{"type": "none"}],
    [exp_("2026-03-09T00:00", "3DS frictionless flag on low-value online txns, 5%")],
    "NO_ANOMALY",
    [],
    "ignore",
)
add(
    "S27_pure_noise_with_deploy",
    "pure_noise",
    A,
    "2026-03-04",
    "hard",
    [{"type": "none"}],
    [
        dep(
            "2026-03-03T09:00",
            "android",
            "5.4",
            "Card order flow: delivery address autocomplete; crash fix on Pixel 8",
        ),
        vnd("2026-03-04T03:00", "vendor_a", "Scheduled maintenance completed"),
    ],
    "NO_ANOMALY",
    [],
    "ignore",
)
add(
    "S28_tiny_segment_web_de",
    "tiny_segment",
    A,
    "2026-03-03",
    "hard",
    [
        {
            "type": "rate_multiplier",
            "step": "kyc_submitted",
            "filter": {"platform": "web", "country": "DE"},
            "magnitude": 0.02,
            "window": W("2026-03-03", "2026-03-03"),
        }
    ],
    [exp_("2026-03-02T00:00", "Referral reward GBP 20 vs GBP 10, 50%")],
    "RATE_CHANGE_LOCALIZED",
    [{"platform": "web", "country": "DE"}],
    "rollback_or_hotfix",
)
add(
    "S29_distractor_deploy_vendor",
    "distractor_deploy",
    A,
    "2026-03-19",
    "hard",
    [
        {
            "type": "vendor_outage",
            "vendor": "vendor_b",
            "step": "kyc_passed",
            "window": W("2026-03-19T05:00", "2026-03-19T19:00"),
        }
    ],
    [
        dep(
            "2026-03-19T09:00", "android", "5.5", "Staged rollout to 50%; KYC selfie capture tweaks"
        ),
        vnd("2026-03-19T05:30", "vendor_b", "Elevated error rates on liveness endpoint"),
    ],
    "RATE_CHANGE_LOCALIZED",
    [{"kyc_vendor": "vendor_b"}],
    "escalate_vendor",
)
add(
    "S30_context_only_web_kyc_upload",
    "context_only",
    A,
    "2026-03-06",
    "medium",
    [
        {
            "type": "rate_multiplier",
            "step": "kyc_submitted",
            "filter": {"platform": "web"},
            "magnitude": 0.02,
            "window": W("2026-03-04", "2026-03-06"),
        }
    ],
    [
        {
            "source": "deploy",
            "ts": "2026-03-04T08:00",
            "platform": "web",
            "version": "web-2026.03.06",
            "note": "Web onboarding: new ID-upload widget behind feature flag, 100%",
        },
        cmp_("2026-03-02T00:00", "paid_social", "FR", "FR launch retargeting"),
    ],
    "RATE_CHANGE_LOCALIZED",
    [{"platform": "web"}],
    "rollback_or_hotfix",
)

OUT.mkdir(parents=True, exist_ok=True)
for s in S:
    (OUT / f"{s['id']}.yaml").write_text(yaml.safe_dump(s, sort_keys=False, allow_unicode=True))
print(len(S), "scenarios")
