"""Base rates within ±1pp of SPEC §4 targets."""

from datetime import timedelta

import pytest

from kf.generator import world as W
from kf.metrics import registry as reg

TARGETS = {
    "kyc_submitted/signups": 0.78,
    "kyc_passed/kyc_submitted": 0.86,
    "card_ordered/kyc_passed": 0.80,
    "activated_48h_client/card_ordered": 0.72,
}


def test_funnel_base_rates(world: W.World) -> None:
    f = world.cube_funnel
    mature = f[f["date"] <= f["date"].max() - timedelta(days=2)]
    m = reg.get_metric("activation_rate_48h")
    for label, num, den in reg.step_counts(m, mature):
        assert num / den == pytest.approx(TARGETS[label], abs=0.01), label
    assert reg.value(m, mature) == pytest.approx(0.39, abs=0.01)


def test_shares_and_auth(world: W.World) -> None:
    f = world.cube_funnel
    share = f.groupby("country")["signups"].sum() / f["signups"].sum()
    assert share["UK"] == pytest.approx(0.55, abs=0.01)
    assert reg.value(reg.get_metric("card_auth_rate"), world.cube_auth) == pytest.approx(
        0.94, abs=0.01
    )
    assert world.cube_auth["attempts"].sum() < 4_000_000


def test_client_server_gap(world: W.World) -> None:
    f = world.cube_funnel
    gap = 1 - f["activated_48h_client"].sum() / f["activated_48h_server"].sum()
    assert gap == pytest.approx(0.015, abs=0.003)
