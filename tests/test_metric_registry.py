"""R9: metric definitions live only in config/metrics.yaml; tree product identity."""

import math
import re
from pathlib import Path

from kf.generator import world as W
from kf.metrics import registry as reg

SRC = Path(__file__).resolve().parents[1] / "src" / "kf"
ANALYSIS = ["metrics", "detect", "decompose", "triage", "agent", "memo", "ledger", "eval", "llm"]


def test_no_metric_columns_outside_registry() -> None:
    cols = set()
    for m in reg.registry().values():
        cols |= set(m.count_columns())
    pat = re.compile(r"[\"'](" + "|".join(sorted(cols)) + r")[\"']")
    offenders = []
    for pkg in ANALYSIS:
        for p in (SRC / pkg).rglob("*.py"):
            for n, line in enumerate(p.read_text().splitlines(), 1):
                if pat.search(line):
                    offenders.append(f"{p.relative_to(SRC)}:{n}: {line.strip()}")
    assert not offenders, "metric columns hard-coded outside the registry:\n" + "\n".join(offenders)


def test_tree_product_identity(world: W.World) -> None:
    m = reg.get_metric("activation_rate_48h")
    for d, g in world.cube_funnel.groupby("date"):
        prod = math.prod(n / den for _, n, den in reg.step_counts(m, g))
        assert abs(prod - reg.value(m, g)) < 1e-12, d


def test_registry_fields() -> None:
    m = reg.get_metric("activation_rate_48h")
    assert m.maturity_hours == 48 and m.numerator_truth and len(m.tree_steps()) == 4
