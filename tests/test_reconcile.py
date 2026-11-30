"""§6.4: tracking loss is detected; a real drop (client and server together) is not."""

from datetime import date

from kf.agent.engine import Investigation
from kf.config import day_index
from kf.generator import world as W
from kf.triage.reconcile import reconcile

HIST = [0.015, 0.016, 0.014, 0.015, 0.017, 0.013, 0.015, 0.016] * 3


def test_concentrated_loss_flags() -> None:
    # server 1000; client 900 -> gap 10% >> 1.5% ± ~0.1pp; excess concentrated in ios/7.3
    segs = [
        (("ios", "7.3"), 300.0, 400.0),
        (("ios", "7.2"), 99.0, 100.0),
        (("android", "5.2"), 493.0, 500.0),
    ]
    st = reconcile(HIST, sum(s[1] for s in segs), sum(s[2] for s in segs), segs)
    assert st.gap_flag and st.concentrated and st.flag and st.top_segment == ("ios", "7.3")


def test_spread_loss_not_concentrated() -> None:
    segs = [((p, v), 300.0, 333.0) for p, v in [("ios", "7.3"), ("ios", "7.2"), ("android", "5.2")]]
    st = reconcile(HIST, 900.0, 999.0, segs)
    assert st.gap_flag and not st.concentrated and not st.flag


def test_real_drop_not_flagged(base: W.BaseWorld) -> None:
    d = date(2026, 3, 11)
    i = day_index(d)
    crash = W.Mods(shifts=[W.LogitShift(3, {"platform": ["ios"]}, i, i, -1.5)])
    inv = Investigation(W.realize(base, crash), "activation_rate_48h", d)
    assert inv.stats.alert
    assert not inv.reconcile_client_server().flag


def test_tracking_loss_detected(base: W.BaseWorld) -> None:
    d = date(2026, 3, 18)
    i = day_index(d)
    drop = W.Mods(
        client_drops=[W.ClientDrop({"platform": ["ios"], "app_version": ["7.5"]}, i, i, 0.6)]
    )
    r = Investigation(W.realize(base, drop), "activation_rate_48h", d).reconcile_client_server()
    assert r.flag and r.top_segment == {"platform": "ios", "app_version": "7.5"}
