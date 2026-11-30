"""Print the README results table from the latest eval reports (dev, holdout if present)."""

from __future__ import annotations

import json
from pathlib import Path

REPORTS = Path(__file__).resolve().parents[1] / "eval" / "reports"


def latest(split: str) -> dict | None:
    files = sorted(REPORTS.glob(f"{split}_*.json"))
    return json.loads(files[-1].read_text()) if files else None


def main() -> None:
    dev, hold = latest("dev"), latest("holdout")
    det = dev["agents"]["deterministic"] if dev else None
    llm = dev["agents"].get("llm") if dev else None
    hdet = hold["agents"]["deterministic"] if hold else None
    print("| Metric | Target | Dev (deterministic) | Dev (LLM) | Holdout |")
    print("|---|---|---|---|---|")
    for t in det["targets"]:

        def val(a: dict | None, name: str = t["metric"]) -> str:
            if a is None:
                return "not run"
            v = next(x for x in a["targets"] if x["metric"] == name)["value"]
            return "n/a" if v is None else str(v)

        print(f"| {t['metric']} | {t['target']} | {val(det)} | {val(llm)} | {val(hdet)} |")


if __name__ == "__main__":
    main()
