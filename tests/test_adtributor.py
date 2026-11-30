"""§6.7: recovers a planted cause; zero-count and new segments; parsimony collapse."""

from datetime import date

import numpy as np

from kf.agent.engine import Investigation
from kf.config import day_index
from kf.decompose import adtributor as dc
from kf.generator import world as W


def test_planted_single_segment() -> None:
    # five segments, equal traffic; segment c's rate halves
    den = np.full(5, 1000.0)
    num0 = np.full(5, 400.0)
    num1 = num0.copy()
    num1[2] = 200.0
    els = dc.element_stats("d", list("abcde"), num0, den, num1, den)
    res = dc.select(els)
    assert [e.value for e in res.selected] == ["c"]
    assert abs(res.selected[0].ep - 1.0) < 1e-9


def test_zero_and_new_segments() -> None:
    num0, den0 = np.array([400.0, 0.0, 300.0]), np.array([1000.0, 0.0, 1000.0])
    num1, den1 = np.array([400.0, 50.0, 0.0]), np.array([1000.0, 500.0, 0.0])
    els = dc.element_stats("d", ["a", "new", "gone"], num0, den0, num1, den1)
    assert all(np.isfinite([e.ep for e in els])) and all(np.isfinite([e.surprise for e in els]))
    assert dc.js_term(0.0, 0.0) == 0.0 and dc.js_term(0.3, 0.0) > 0


def test_collapse_children_to_parent() -> None:
    child = [
        dc.Element("country", c, ep, 0.01, 0.1, 0.1, 0, 0, 0, 0)
        for c, ep in [("DE", 0.6), ("FR", 0.35)]
    ]
    parent = [dc.Element("kyc_vendor", "vendor_b", 0.95, 0.01, 0.3, 0.3, 0, 0, 0, 0)]
    res = dc.DimResult("country", child, selected=child)
    out = dc.collapse(
        res,
        "kyc_vendor",
        {"UK": "vendor_a", "IE": "vendor_a", "DE": "vendor_b", "FR": "vendor_b"},
        {"UK", "IE", "DE", "FR"},
        parent,
    )
    assert [e.value for e in out.selected] == ["vendor_b"]


def test_engine_localizes_route(base: W.BaseWorld) -> None:
    d = date(2026, 3, 19)
    i = day_index(d)
    mods = W.Mods(auth_spikes=[W.AuthSpike({"acquirer_route": ["route_2"]}, i, i, "91", 0.07, "t")])
    cands = Investigation(W.realize(base, mods), "card_auth_rate", d).localize()
    assert cands[0].segment_filter == {"acquirer_route": "route_2"}
    assert cands[0].explained_share.value > 0.8
