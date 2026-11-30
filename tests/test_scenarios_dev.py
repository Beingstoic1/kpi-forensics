"""Each dev scenario validates, injects and runs end to end in deterministic mode.
Class accuracy is measured by `kf eval`, not asserted here (R10: no hard-coded answers)."""

from pathlib import Path

import pytest

from kf.eval.runner import run_one
from kf.generator import world as W
from kf.inject import injector
from kf.inject.schema import load_scenario

pytestmark = pytest.mark.slow
PATHS = sorted((Path(__file__).resolve().parents[1] / "scenarios" / "dev").glob("*.yaml"))


def test_enough_scenarios() -> None:
    assert len(PATHS) >= 30


@pytest.mark.parametrize("path", PATHS, ids=[p.stem for p in PATHS])
def test_scenario_end_to_end(path: Path, base: W.BaseWorld) -> None:
    sc = load_scenario(path)
    assert sc.expected.explained_share is None, "labels are computed by the injector, never typed"
    gt = injector.ground_truth(base, sc)
    if injector.flatten(sc.injections):
        assert gt.value_injected != gt.value_counterfactual or sc.injections[0].type == "calendar"
    rec = run_one(base, sc, "deterministic")
    assert rec.verdict["class"]
    assert rec.scores["lint_violations"] == 0
    assert rec.scores["fidelity_ok"]
