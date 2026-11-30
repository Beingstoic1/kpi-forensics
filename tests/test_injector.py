"""§9.2: counterfactual ground truth from diffing worlds generated with the same seed."""

from pathlib import Path

from kf.generator import world as W
from kf.inject import injector
from kf.inject.schema import Scenario, load_scenario

DEV = Path(__file__).resolve().parents[1] / "scenarios" / "dev"


def test_rate_multiplier_truth(base: W.BaseWorld) -> None:
    sc = load_scenario(DEV / "S04_android_kyc_crash_5_4.yaml")
    gt = injector.ground_truth(base, sc)
    assert gt.value_injected < gt.value_counterfactual
    assert gt.explained_share is not None and gt.explained_share > 0.5
    assert 0.1 < gt.per_injection[0].affected_share < 0.3


def test_counterfactual_only_changes_injected_users(base: W.BaseWorld) -> None:
    sc = load_scenario(DEV / "S13_route2_degradation.yaml")
    inj = injector.apply(base, sc)
    cf = W.realize(base, injector.counterfactual_mods(injector.flatten(sc.injections), {0}, sc.id))
    a, c = inj.cube_auth, cf.cube_auth
    diff = a["approvals"].to_numpy() != c["approvals"].to_numpy()
    rows = a.loc[diff]
    assert (
        len(rows) > 0
        and set(rows["acquirer_route"]) == {"route_2"}
        and set(rows["date"].astype(str)) == {"2026-03-19"}
    )
    assert (a["attempts"].to_numpy() == c["attempts"].to_numpy()).all()


def test_null_scenario_has_no_truth(base: W.BaseWorld) -> None:
    sc = load_scenario(DEV / "S25_pure_noise_activation.yaml")
    gt = injector.ground_truth(base, sc)
    assert gt.explained_share is None and gt.value_injected == gt.value_counterfactual


def test_schema_rejects_unknown_fields() -> None:
    import pytest
    from pydantic import ValidationError

    with pytest.raises(ValidationError):
        Scenario.model_validate(
            {
                "id": "x",
                "split": "dev",
                "metric": "m",
                "incident_date": "2026-03-01",
                "tier": "easy",
                "injections": [{"type": "none", "bogus": 1}],
                "expected": {"class": "NO_ANOMALY"},
            }
        )
