"""§6.5: shares sum to 1 within 1e-9; sign consistency."""

import math

from hypothesis import assume, given, settings
from hypothesis import strategies as st

from kf.decompose.funnel import funnel_log_decomp

rate = st.floats(0.05, 0.99)


@settings(max_examples=300, deadline=None)
@given(st.lists(st.tuples(rate, rate), min_size=2, max_size=6))
def test_shares_sum_to_one(rs: list[tuple[float, float]]) -> None:
    n0 = [(r0 * 1000, 1000.0) for r0, _ in rs]
    n1 = [(r1 * 1000, 1000.0) for _, r1 in rs]
    f = funnel_log_decomp([str(i) for i in range(len(rs))], n0, n1)
    assume(abs(f.dlog_total) > 1e-6)
    assert f.shares is not None
    assert abs(sum(f.shares) - 1.0) < 1e-9
    m0 = math.prod(a / b for a, b in n0)
    m1 = math.prod(a / b for a, b in n1)
    assert abs(f.dlog_total - (math.log(m1) - math.log(m0))) < 1e-9
    for k in range(len(rs)):
        r0, r1 = f.rate0[k], f.rate1[k]
        if abs(r1 - r0) > 1e-12:
            assert (f.dlog[k] > 0) == (r1 > r0)


def test_zero_rate_is_degenerate() -> None:
    f = funnel_log_decomp(["a", "b"], [(0.0, 10.0), (5.0, 10.0)], [(3.0, 10.0), (5.0, 10.0)])
    assert f.degenerate and f.shares is None
