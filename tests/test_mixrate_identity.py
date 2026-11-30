"""§6.6: rate + mix == ΔM exactly; centred per-segment contributions sum to ΔM."""

import numpy as np
from hypothesis import given, settings
from hypothesis import strategies as st

from kf.decompose.mixrate import mix_rate

seg = st.lists(
    st.tuples(
        st.integers(0, 5000), st.integers(0, 5000), st.integers(0, 5000), st.integers(0, 5000)
    ),
    min_size=1,
    max_size=12,
)


@settings(max_examples=300, deadline=None)
@given(seg)
def test_identity(rows: list[tuple[int, int, int, int]]) -> None:
    den0 = np.array([max(r[0], 1) for r in rows], float)
    den1 = np.array([max(r[2], 1) for r in rows], float)
    num0 = np.array([min(r[1], den0[i]) for i, r in enumerate(rows)], float)
    num1 = np.array([min(r[3], den1[i]) for i, r in enumerate(rows)], float)
    mr = mix_rate(num0, den0, num1, den1)
    assert abs(mr.rate_effect + mr.mix_effect - mr.delta) < 1e-12
    assert abs(mr.contrib.sum() - mr.delta) < 1e-12


def test_zero_and_new_segments() -> None:
    # segment 2 is new (no baseline), segment 3 disappears
    mr = mix_rate(
        np.array([50, 0, 10.0]),
        np.array([100, 0, 20.0]),
        np.array([40, 30, 0.0]),
        np.array([100, 60, 0.0]),
    )
    assert abs(mr.rate_effect + mr.mix_effect - mr.delta) < 1e-12
    assert mr.r0[1] == mr.r1[1] and mr.r1[2] == mr.r0[2]


def test_simpson_mix_only() -> None:
    # rates identical in both periods, low-rate segment grows: all of ΔM is mix
    mr = mix_rate(
        np.array([40, 20.0]), np.array([100, 100.0]), np.array([40, 60.0]), np.array([100, 300.0])
    )
    assert mr.delta < 0 and abs(mr.rate_effect) < 1e-12 and abs(mr.mix_effect - mr.delta) < 1e-12
    assert (
        mr.contrib[1] < 0 < mr.contrib[0] or mr.contrib[1] < 0
    )  # the growing low-rate segment carries the drop
