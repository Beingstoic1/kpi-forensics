"""§6.8: one fixture per class, plus rule-order tests. Includes the Simpson's-paradox fixture."""

from datetime import date

from kf.agent.engine import Investigation
from kf.config import day_index
from kf.generator import world as W
from kf.triage.classify import Cand, Facts, MixDim, decide

LOC = Cand("app_version=5.4", 0.9, 0.2)


def test_each_class() -> None:
    assert decide(Facts(completeness_flag=True)).cls == "DATA_PIPELINE"
    assert decide(Facts(immature=True)).cls == "DATA_PIPELINE"
    assert decide(Facts(reconcile_flag=True, alert=True)).cls == "INSTRUMENTATION"
    assert decide(Facts(alert=False)).cls == "NO_ANOMALY"
    assert (
        decide(Facts(alert=True, calendar_flag=True, calendar_in_band=True)).cls
        == "CALENDAR_EXPECTED"
    )
    assert decide(Facts(alert=True, mix_dims=[MixDim("channel", 0.8, True)])).cls == "MIX_SHIFT"
    multi = Facts(
        alert=True, top=Cand("a", 0.5, 0.2), second=Cand("b", 0.4, 0.15), second_residual_sigmas=3.0
    )
    assert decide(multi).cls == "MULTI_CAUSE"
    assert decide(Facts(alert=True, top=LOC)).cls == "RATE_CHANGE_LOCALIZED"
    assert (
        decide(Facts(alert=True, top=Cand("UK", 0.55, 0.55), min_rate_share=0.9)).cls
        == "RATE_CHANGE_BROAD"
    )
    assert (
        decide(Facts(alert=True, top=Cand("UK", 0.55, 0.55), min_rate_share=0.2)).cls
        == "INCONCLUSIVE"
    )


def test_rule_order() -> None:
    # pipeline beats instrumentation beats everything
    assert (
        decide(Facts(completeness_flag=True, reconcile_flag=True, alert=True, top=LOC)).cls
        == "DATA_PIPELINE"
    )
    assert decide(Facts(reconcile_flag=True, alert=False)).cls == "INSTRUMENTATION"
    # no alert beats a calendar day
    assert decide(Facts(alert=False, calendar_flag=True, calendar_in_band=True)).cls == "NO_ANOMALY"
    # calendar outside its band falls through
    assert (
        decide(Facts(alert=True, calendar_flag=True, calendar_in_band=False, top=LOC)).cls
        == "RATE_CHANGE_LOCALIZED"
    )
    # mix shift beats a localized candidate
    assert (
        decide(Facts(alert=True, mix_dims=[MixDim("channel", 0.7, True)], top=LOC)).cls
        == "MIX_SHIFT"
    )
    # mix that is not flat does not count
    assert (
        decide(Facts(alert=True, mix_dims=[MixDim("channel", 0.7, False)], top=LOC)).cls
        == "RATE_CHANGE_LOCALIZED"
    )
    # a second cause without lift is not a cause
    weak = Facts(alert=True, top=LOC, second=Cand("mid", 0.3, 0.45), second_residual_sigmas=3.0)
    assert decide(weak).cls == "RATE_CHANGE_LOCALIZED"


def test_simpsons_paradox_is_mix_shift(base: W.BaseWorld) -> None:
    # paid_social triples: every channel's rate is flat, the aggregate falls
    d = date(2026, 3, 12)
    i = day_index(d)
    mods = W.Mods(extra=[W.ExtraTraffic({"channel": ["paid_social"]}, i, i, 1.6, "simpson")])
    inv = Investigation(W.realize(base, mods), "activation_rate_48h", d)
    mr = inv.mix_rate("channel")
    assert mr.all_segments_flat and mr.mix_share.value >= 0.6 and mr.delta.value < 0
    assert inv.verdict().cls == "MIX_SHIFT"
