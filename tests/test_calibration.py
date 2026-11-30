"""§10 null calibration: 200 pure-noise days, alert rate inside the binomial 95% CI."""

import pytest

from kf.eval.calibration import null_calibration


@pytest.mark.slow
def test_null_calibration() -> None:
    r = null_calibration(200)
    assert r["n_days"] == 200
    assert r["inside_ci"], r
