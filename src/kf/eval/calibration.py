"""Null calibration (SPEC §10): alert rate on pure-noise days vs the threshold's expected rate."""

from __future__ import annotations

import math
from datetime import timedelta
from typing import Any

from scipy import stats

from kf.detect import anomaly as an
from kf.engine_config import cfg
from kf.generator import world as W
from kf.metrics import registry as reg
from kf.triage import calendar as cal


def null_calibration(
    n_days: int = 200, seeds: tuple[int, ...] = (101, 102, 103, 104)
) -> dict[str, Any]:
    c = cfg()["anomaly"]
    zthr = float(c["z_threshold"])
    p_expected = 2 * (1 - stats.norm.cdf(zthr))
    z_alerts = full_alerts = cusum_alarms = n = 0
    metrics = ["activation_rate_48h", "card_auth_rate"]
    per_seed = max(1, math.ceil(n_days / (len(seeds) * len(metrics))))
    for seed in seeds:
        world = W.generate(seed)
        dates = [world.start + timedelta(days=i) for i in range(world.days)]
        for mname in metrics:
            m = reg.get_metric(mname)
            cube = world.cube_funnel if m.cube == "cube_funnel_daily" else world.cube_auth
            s = reg.daily(m, cube, dates)
            excl = cal.excluded_days(world.start, world.days, m.calendar)
            last = world.days - 3  # skip immature cohorts
            days = [i for i in range(35, last) if i not in excl][:per_seed]
            for i in days:
                if n >= n_days:
                    break
                st = an.analyse(
                    s["value"].tolist(), s["num"].tolist(), s["den"].tolist(), i, excl - {i}
                )
                n += 1
                z_hit = abs(st.z) >= zthr and abs(st.delta_rel) >= float(c["min_rel_change"])
                z_alerts += int(z_hit)
                cusum_alarms += int(st.cusum_alarm)
                full_alerts += int(st.alert)
    lo = int(stats.binom.ppf(0.025, n, p_expected))
    hi = int(stats.binom.ppf(0.975, n, p_expected))
    return {
        "n_days": n,
        "expected_rate": p_expected,
        "ci95_count": [lo, hi],
        "z_alerts": z_alerts,
        "z_alert_rate": z_alerts / n if n else 0.0,
        "cusum_alarms": cusum_alarms,
        "full_alert_rate": full_alerts / n if n else 0.0,
        "inside_ci": lo <= z_alerts <= hi,
    }
