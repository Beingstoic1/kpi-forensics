"""Write the operational context corpus (data/context/*.csv). Run once; output is committed.
Deploy rows follow the release schedule in config/generator.yaml."""

from __future__ import annotations

import csv
from datetime import date, datetime, time, timedelta
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
cfg = yaml.safe_load((ROOT / "config/generator.yaml").read_text())
out = ROOT / "data/context"

NOTES = {
    "7.1": "Home screen: spending insights card; crash fixes in statements export",
    "7.2": "Card activation screen: new illustration; Apple Pay provisioning retries",
    "7.3": "Analytics SDK 3.9 to 4.0; onboarding copy refresh",
    "7.4": "Card order flow: delivery address autocomplete; minor accessibility fixes",
    "7.5": "Savings pots redesign; analytics SDK 4.0.2 patch",
    "7.6": "Push notification preferences; dark mode polish",
    "5.1": "Statements export to PDF; dependency upgrades",
    "5.2": "New KYC SDK (document capture v2); camera permission prompt moved",
    "5.3": "Referral screen redesign; Kotlin 2.1 migration",
    "5.4": "Card order flow: delivery address autocomplete; crash fix on Pixel 8",
    "5.5": "Biometric login on Android 15; KYC selfie capture tweaks",
    "5.6": "Savings pots redesign",
}
rows = []
for pf in ("ios", "android"):
    for ver, d in cfg["releases"][pf]["schedule"]:
        d = d if isinstance(d, date) else date.fromisoformat(str(d))
        for off, pct in cfg["releases"]["rollout"]:
            ts = datetime.combine(d + timedelta(days=int(off)), time(9, 0))
            rows.append(
                {
                    "event_id": f"DEP-{pf}-{ver}-{int(pct * 100)}",
                    "ts": ts.isoformat(timespec="minutes"),
                    "platform": pf,
                    "version": ver,
                    "rollout_pct": int(pct * 100),
                    "owner_team": f"mobile-{pf}",
                    "note": NOTES[ver] if off == 0 else f"Staged rollout to {int(pct * 100)}%",
                }
            )
rows.sort(key=lambda r: r["ts"])


def write(name: str, data: list[dict[str, object]]) -> None:
    with (out / name).open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(data[0]))
        w.writeheader()
        w.writerows(data)


write("deploy_log.csv", rows)
write(
    "experiment_log.csv",
    [
        {
            "event_id": f"EXP-{i:02d}",
            "start": s,
            "end": e,
            "surface": sf,
            "allocation": a,
            "primary_metric": pm,
            "owner": o,
            "description": d,
        }
        for i, (s, e, sf, a, pm, o, d) in enumerate(
            [
                (
                    "2026-01-12",
                    "2026-01-26",
                    "onboarding_welcome",
                    "50%",
                    "kyc_submitted_rate",
                    "growth",
                    "Welcome carousel: 3 slides vs 1",
                ),
                (
                    "2026-01-19",
                    "2026-02-09",
                    "card_order",
                    "20%",
                    "card_ordered_rate",
                    "cards",
                    "Metal card upsell banner",
                ),
                (
                    "2026-01-26",
                    "2026-02-16",
                    "pricing_page",
                    "50%",
                    "plan_upgrade_rate",
                    "monetisation",
                    "Annual plan anchor price",
                ),
                (
                    "2026-02-02",
                    "2026-02-23",
                    "kyc_intro",
                    "10%",
                    "kyc_submitted_rate",
                    "onboarding",
                    "Explain why ID is needed, before the camera",
                ),
                (
                    "2026-02-09",
                    "2026-03-02",
                    "push_reactivation",
                    "30%",
                    "dau",
                    "engagement",
                    "Weekly spending digest push",
                ),
                (
                    "2026-02-16",
                    "2026-03-09",
                    "card_activation",
                    "50%",
                    "activation_rate_48h",
                    "cards",
                    "Activation reminder email at 24h",
                ),
                (
                    "2026-02-23",
                    "2026-03-16",
                    "savings",
                    "20%",
                    "pots_created",
                    "savings",
                    "Round-ups default on",
                ),
                (
                    "2026-03-02",
                    "2026-03-23",
                    "referral",
                    "50%",
                    "referral_signups",
                    "growth",
                    "Referral reward GBP 20 vs GBP 10",
                ),
                (
                    "2026-03-09",
                    "2026-03-30",
                    "checkout_3ds",
                    "5%",
                    "card_auth_rate",
                    "payments",
                    "3DS frictionless flag on low-value online txns",
                ),
                (
                    "2026-03-16",
                    "2026-04-04",
                    "home_feed",
                    "50%",
                    "dau",
                    "engagement",
                    "Ranked home feed",
                ),
                (
                    "2026-03-23",
                    "2026-04-04",
                    "onboarding_selfie",
                    "10%",
                    "kyc_passed_rate",
                    "onboarding",
                    "Selfie liveness: passive check",
                ),
                (
                    "2026-03-30",
                    "2026-04-04",
                    "card_controls",
                    "50%",
                    "card_auth_rate",
                    "payments",
                    "Online payments toggle in card settings",
                ),
            ]
        )
    ],
)
write(
    "marketing_calendar.csv",
    [
        {
            "event_id": f"CMP-{i:02d}",
            "start": s,
            "end": e,
            "channel": ch,
            "country": c,
            "daily_budget_gbp": b,
            "description": d,
        }
        for i, (s, e, ch, c, b, d) in enumerate(
            [
                (
                    "2026-01-05",
                    "2026-01-18",
                    "paid_social",
                    "UK",
                    4000,
                    "New-year budgeting creative, broad targeting",
                ),
                (
                    "2026-01-19",
                    "2026-02-01",
                    "partner",
                    "IE",
                    1500,
                    "Partner bank switching campaign",
                ),
                (
                    "2026-02-09",
                    "2026-02-15",
                    "app_store_search",
                    "DE",
                    2500,
                    "Apple Search Ads: brand + competitor terms",
                ),
                (
                    "2026-02-16",
                    "2026-02-22",
                    "paid_social",
                    "ALL",
                    18000,
                    "Spring creator burst, lookalike audiences",
                ),
                (
                    "2026-02-23",
                    "2026-03-08",
                    "referral",
                    "UK",
                    0,
                    "Referral double-reward fortnight",
                ),
                ("2026-03-02", "2026-03-15", "paid_social", "FR", 2000, "FR launch retargeting"),
                (
                    "2026-03-09",
                    "2026-03-15",
                    "paid_social",
                    "UK",
                    22000,
                    "Creator burst: student segment, TikTok + Reels",
                ),
                (
                    "2026-03-16",
                    "2026-03-29",
                    "app_store_search",
                    "UK",
                    3000,
                    "Search ads: travel card terms",
                ),
                (
                    "2026-03-18",
                    "2026-03-24",
                    "paid_social",
                    "ALL",
                    20000,
                    "Easter travel burst, broad lookalikes",
                ),
                ("2026-03-23", "2026-04-04", "partner", "DE", 1200, "Neo-broker cross-promotion"),
            ]
        )
    ],
)
write(
    "vendor_incidents.csv",
    [
        {
            "event_id": f"VND-{i:02d}",
            "ts_start": s,
            "ts_end": e,
            "vendor": v,
            "component": c,
            "severity": sv,
            "status_page_text": t,
        }
        for i, (s, e, v, c, sv, t) in enumerate(
            [
                (
                    "2026-01-14T02:00",
                    "2026-01-14T02:40",
                    "vendor_a",
                    "webhooks",
                    "minor",
                    "Delayed webhook delivery; all events delivered",
                ),
                (
                    "2026-01-28T13:10",
                    "2026-01-28T13:25",
                    "vendor_b",
                    "dashboard",
                    "minor",
                    "Dashboard login errors; API unaffected",
                ),
                (
                    "2026-02-11T21:00",
                    "2026-02-11T21:30",
                    "card_processor",
                    "reporting",
                    "minor",
                    "Settlement report generation delayed",
                ),
                (
                    "2026-03-04T03:00",
                    "2026-03-04T04:00",
                    "vendor_a",
                    "api",
                    "minor",
                    "Scheduled maintenance completed",
                ),
                (
                    "2026-03-21T10:00",
                    "2026-03-21T10:20",
                    "acquirer_route_1",
                    "api",
                    "minor",
                    "Elevated latency in EU-West, resolved",
                ),
                (
                    "2026-03-27T01:00",
                    "2026-03-27T01:30",
                    "vendor_b",
                    "webhooks",
                    "minor",
                    "Webhook retries for a subset of customers",
                ),
            ]
        )
    ],
)
print("context corpus written")
