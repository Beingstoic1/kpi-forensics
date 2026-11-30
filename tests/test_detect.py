"""§6.1–6.2 on hand-built series; expected values computed by hand in the comments."""

import math
from datetime import date, datetime

import pytest

from kf.detect import anomaly as an
from kf.detect import completeness as comp


def test_baseline_median_same_weekday() -> None:
    # day 28's baseline days are 21, 14, 7, 0 with values 10, 12, 11, 13 -> median 11.5
    vals = [float("nan")] * 29
    for i, v in zip([0, 7, 14, 21], [13, 11, 12, 10], strict=True):
        vals[i] = v
    vals[28] = 20.0
    assert an.baseline_days(28, set()) == [21, 14, 7, 0]
    assert an.baseline_value(vals, 28, set()) == 11.5
    # excluding day 21 (a holiday) -> median(12, 11, 13) = 12
    assert an.baseline_value(vals, 28, {21}) == 12.0


def test_robust_sigma_and_z() -> None:
    # residuals [-2,-1,0,1,2]: median 0, |r| = [2,1,0,1,2] -> MAD 1 -> sigma 1.4826
    s = an.robust_sigma([-2, -1, 0, 1, 2])
    assert s == pytest.approx(1.4826)
    # z = (16 - 10)/1.4826 = 4.047
    assert an.robust_z(16, 10, s) == pytest.approx(4.0469, abs=1e-4)
    assert math.isnan(an.robust_z(1, 0, 0.0))


def test_binomial_z() -> None:
    # p0 = 0.5, n = 100: se = 0.05; (0.6-0.5)/0.05 = 2
    assert an.binomial_z(0.6, 0.5, 100) == pytest.approx(2.0)


def test_cusum_hand_computed() -> None:
    # devs = [-1, -1, -1, 2], k=0.5
    # S⁻: max(0, 0+1-0.5)=0.5 -> 1.0 -> 1.5 -> max(0, 1.5-2-0.5)=0
    # S⁺: 0, 0, 0, max(0, 0+2-0.5)=1.5
    lo, hi = an.cusum([-1, -1, -1, 2], k=0.5)
    assert lo == [0.5, 1.0, 1.5, 0.0]
    assert hi == [0.0, 0.0, 0.0, 1.5]


def test_cusum_alarm_on_drift() -> None:
    # 12 days at -1σ: S⁻ grows by 0.5/day -> 6.0 >= h=5
    lo, _ = an.cusum([-1.0] * 12)
    assert lo[-1] == pytest.approx(6.0) and max(lo) >= 5


def test_completeness_ratio() -> None:
    # rows on d-7..d-28 = 100, 110, 90, 105 -> median 102.5; 61.5/102.5 = 0.6
    rows = [0.0] * 29
    for i, v in zip([21, 14, 7, 0], [100, 110, 90, 105], strict=True):
        rows[i] = v
    rows[28] = 61.5
    r = comp.completeness_ratio(rows, 28)
    assert r == pytest.approx(0.6) and comp.is_incomplete(r)
    rows[28] = 95.0
    assert not comp.is_incomplete(comp.completeness_ratio(rows, 28))


def test_maturity() -> None:
    as_of = datetime(2026, 4, 5)
    assert comp.is_immature(date(2026, 4, 4), as_of, 48)
    assert comp.is_immature(date(2026, 4, 3), as_of, 48)
    assert not comp.is_immature(date(2026, 4, 2), as_of, 48)
    assert not comp.is_immature(date(2026, 4, 4), as_of, None)
