"""`kf` command line: generate, investigate, eval, calibrate, export-demo."""

from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Annotated, Any

import typer

from kf import config

app = typer.Typer(
    add_completion=False,
    no_args_is_help=True,
    help="KPI Forensics: root-cause analysis behind a numeric firewall.",
)


@app.command()
def generate(seed: Annotated[int, typer.Option(help="world seed")] = 42) -> None:
    """Generate the synthetic world and write cubes to data/cubes/."""
    from kf.cubes import store
    from kf.generator import world as W
    from kf.metrics import registry as reg

    w = W.generate(seed)
    paths = store.save(w)
    f = w.cube_funnel
    mature = f[f["date"] <= f["date"].max() - __import__("datetime").timedelta(days=2)]
    typer.echo(f"seed {seed}: {len(w.cube_funnel):,} funnel rows, {len(w.cube_auth):,} auth rows")
    m = reg.get_metric("activation_rate_48h")
    for lab, n, d in reg.step_counts(m, mature):
        typer.echo(f"  {lab:38s} {n / d:.4f}")
    typer.echo(f"  {'activation_rate_48h':38s} {reg.value(m, mature):.4f}")
    typer.echo(
        f"  {'card_auth_rate':38s} {reg.value(reg.get_metric('card_auth_rate'), w.cube_auth):.4f}"
    )
    for name, h in store.world_hashes(w).items():
        typer.echo(f"  {name}: sha256 {h[:16]}  -> {paths[name].relative_to(config.ROOT)}")


def _client(provider: str, record: bool, kind: str = "cheap"):  # type: ignore[no-untyped-def]
    from kf.llm.client import make_client

    return make_client(provider, "record" if record else "replay", kind)


@app.command()
def investigate(
    scenario: Annotated[str, typer.Argument(help="scenario id (or prefix) in scenarios/dev")],
    agent: str = "deterministic",
    provider: str = "anthropic",
    record: bool = False,
) -> None:
    """Run one scenario end to end and print the rendered memo."""
    from kf.eval.runner import run_one
    from kf.generator import world as W
    from kf.inject.schema import load_scenario

    p = next((config.SCENARIO_DIR / "dev").glob(f"{scenario}*.yaml"), None)
    if p is None:
        raise typer.BadParameter(f"no scenario matching {scenario}")
    sc = load_scenario(p)
    rec = run_one(
        W.build_base(sc.seed or int(config.generator_config()["seed"])),
        sc,
        agent,
        _client(provider, record) if agent == "llm" else None,
    )
    typer.echo(rec.memo_markdown)
    typer.echo(f"scores: {json.dumps(rec.scores)}")


@app.command(name="eval")
def eval_cmd(
    split: str = "dev",
    agent: Annotated[str, typer.Option(help="deterministic | llm | both")] = "deterministic",
    provider: str = "anthropic",
    record: bool = False,
    kind: Annotated[str, typer.Option(help="cheap | agent model env var")] = "cheap",
) -> None:
    """Evaluate on a split; writes eval/reports/{split}_{timestamp}.json and .md."""
    from kf.eval.runner import evaluate

    agents = ["deterministic", "llm"] if agent == "both" else [agent]
    rep = evaluate(split, agents, llm=_client(provider, record, kind) if "llm" in agents else None)
    gate_fail = False
    for a, body in rep["agents"].items():
        typer.echo(f"== {a}")
        for t in body["targets"]:
            mark = "ok " if t["met"] else "-- " if t["met"] is None else "MISS"
            typer.echo(f"  {mark} {t['metric']:30s} {t['value']}  (target {t['target']})")
        s = body["summary"]
        gate_fail |= s["linter_violations"] > 0 or (s["memo_fidelity"] or 0) < 1.0
    typer.echo(f"report: {rep['_path']}")
    if gate_fail:
        typer.echo("HARD GATE FAILED: linter violations or memo fidelity", err=True)
        raise typer.Exit(1)


@app.command()
def calibrate(days: int = 200) -> None:
    """Null calibration: alert rate on pure-noise days vs the threshold's binomial 95% CI."""
    from kf.eval.calibration import null_calibration

    r = {k: (float(v) if hasattr(v, "item") else v) for k, v in null_calibration(days).items()}
    out = config.EVAL_DIR / "reports" / "calibration.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(r, indent=2))
    typer.echo(json.dumps(r, indent=2))
    if not r["inside_ci"]:
        raise typer.Exit(1)


DATASETS: dict[str, tuple[str, list[str]]] = {
    "fintech-demo": ("kf.datasets.fintech_demo", ["activation_rate_48h", "card_auth_rate"]),
    "ieee-cis": ("kf.datasets.ieee_cis", ["fraud_rate"]),
}
RAW_DIR = config.ROOT / "data" / "raw"


def _adapter(name: str) -> tuple[Any, list[str]]:
    """(ingest(raw_dir) -> Dataset, default metrics) for a built-in or mapped dataset."""
    import importlib

    from kf.datasets import generic

    if name in DATASETS:
        mod, metrics = DATASETS[name]
        return importlib.import_module(mod).ingest, metrics
    maps = generic.available()
    if name in maps:
        m = maps[name]
        return (lambda raw: generic.ingest_mapping(m, raw)), m.metrics
    known = sorted([*DATASETS, *maps])
    raise typer.BadParameter(f"unknown dataset {name!r}; known: {known}")


@app.command()
def datasets() -> None:
    """List the datasets KPI Forensics can ingest and whether their raw files are present."""
    from kf.datasets import generic

    rows = [
        ("fintech-demo", "activation_rate_48h, card_auth_rate", "generated: kf demo-data", ""),
        ("ieee-cis", "fraud_rate", "https://www.kaggle.com/competitions/ieee-fraud-detection",
         "competition rules"),
    ]  # fmt: skip
    rows += [(m.name, ", ".join(m.metrics), m.source_url, m.license)
             for m in generic.available().values()]  # fmt: skip
    for name, metrics, src, lic in rows:
        d = RAW_DIR / name
        have = d.exists() and any(p.is_file() for p in d.iterdir())
        typer.echo(f"{'●' if have else '○'} {name:14s} {metrics:38s} {lic:18s} {src}")
    typer.echo(f"\nraw files go in {RAW_DIR.relative_to(config.ROOT)}/<name>/  (● = present)")
    typer.echo("add any CSV/Parquet dataset with a mapping in config/datasets/ (see README there)")


@app.command()
def ingest(
    dataset: Annotated[str, typer.Argument(help="dataset name, e.g. ieee-cis")],
    raw: Annotated[Path | None, typer.Option(help="folder with the raw files")] = None,
) -> None:
    """Build daily cubes from an external dataset's raw files (data/raw/<dataset>/)."""
    ingest_fn, _ = _adapter(dataset)
    try:
        ds = ingest_fn(raw or RAW_DIR / dataset)
    except FileNotFoundError as e:
        typer.echo(str(e), err=True)
        raise typer.Exit(1) from e
    out = ds.save(config.CUBES_DIR)
    for k, df in ds.cubes.items():
        typer.echo(f"{k}: {len(df):,} rows")
    typer.echo(f"{ds.start} .. {ds.start + __import__('datetime').timedelta(ds.days - 1)}")
    typer.echo(f"saved to {out.relative_to(config.ROOT)}  ({ds.notes})")


@app.command()
def scan(
    dataset: Annotated[str, typer.Argument(help="ingested dataset name")],
    metric: Annotated[str | None, typer.Option(help="metric (default: the dataset's)")] = None,
    show_all: Annotated[bool, typer.Option("--all", help="include ongoing-CUSUM days")] = False,
) -> None:
    """List the days on which the detector alerts on an ingested dataset."""
    from kf.datasets import base
    from kf.datasets.run import first_scannable_day
    from kf.datasets.run import scan as do_scan

    _, metrics = _adapter(dataset)
    ds = base.load(dataset, config.CUBES_DIR)
    for m in [metric] if metric else metrics:
        alerts = do_scan(ds, m)
        shown = alerts if show_all else [a for a in alerts if a.kind != "cusum_ongoing"]
        hidden = len(alerts) - len(shown)
        typer.echo(
            f"{m} on {dataset}: {len(shown)} alert days from {first_scannable_day(ds)} "
            "(earlier days have too little history)"
            + ("" if show_all else f"; {hidden} ongoing-CUSUM days hidden (--all)")
        )
        typer.echo(f"  {'date':10s}  {'value':>7s}  {'baseline':>8s}  {'rel':>7s}  {'z':>6s}  kind")
        for a in shown:
            typer.echo(
                f"  {a.date}  {a.value:7.4f}  {a.baseline:8.4f}  {a.delta_rel:+7.1%}  {a.z:+6.1f}"
                f"  {a.kind}"
            )


@app.command()
def analyze(
    dataset: Annotated[str, typer.Argument(help="ingested dataset name")],
    date: Annotated[str, typer.Option(help="day to investigate, YYYY-MM-DD")],
    metric: Annotated[str | None, typer.Option(help="metric (default: the dataset's)")] = None,
    export: Annotated[bool, typer.Option(help="also write the run to web/public/runs")] = False,
) -> None:
    """Investigate one day of an ingested dataset and print the memo."""
    import datetime as dt

    from kf.datasets import base
    from kf.datasets.run import investigate as do_investigate

    _, metrics = _adapter(dataset)
    ds = base.load(dataset, config.CUBES_DIR)
    rec = do_investigate(ds, metric or metrics[0], dt.date.fromisoformat(date))
    typer.echo(rec.memo_markdown)
    typer.echo(f"scores: {json.dumps(rec.scores)}")
    if export:
        _export_run(config.ROOT / "web" / "public" / "runs", rec)
        typer.echo(f"exported web/public/runs/{rec.scenario_id}.json")


def _index_entry(rec) -> dict[str, Any]:  # type: ignore[no-untyped-def]
    from kf.ledger.renderer import placeholders

    v = rec.verdict
    alert_ev = next(e for e in rec.evidence if e["label"] == "relative change vs baseline")
    cited = set(placeholders(rec.memo["tldr"]))
    return {
        "id": rec.scenario_id,
        "metric": rec.metric,
        "date": rec.date,
        "class": v["class"],
        "confidence": v["confidence"],
        "delta_rel": alert_ev,
        "tldr": rec.memo["tldr"],
        "owner": v["owner"],
        "evidence": [e for e in rec.evidence if e["ev_id"] in cited],
        "source": rec.truth.get("dataset", "synthetic"),
        "tier": rec.tier,
        "expected_class": rec.expected.get("class"),
        # sparkline: the last five weeks up to the incident day (chart data, not memo numbers)
        "spark": [p["value"] for p in rec.series if p["date"] <= rec.date][-35:],
    }


def _export_run(runs: Path, rec) -> None:  # type: ignore[no-untyped-def]
    runs.mkdir(parents=True, exist_ok=True)
    (runs / f"{rec.scenario_id}.json").write_text(rec.model_dump_json())
    idx_path = runs / "index.json"
    index = json.loads(idx_path.read_text()) if idx_path.exists() else []
    index = [e for e in index if e["id"] != rec.scenario_id] + [_index_entry(rec)]
    idx_path.write_text(json.dumps(index, indent=1))


@app.command(name="demo-data")
def demo_data(
    csv: Annotated[bool, typer.Option(help="also write CSV copies of the raw tables")] = False,
) -> None:
    """Generate the fintech-demo raw warehouse export (data/raw/fintech-demo/)."""
    from kf.datasets import fintech_demo as fd

    out = fd.export(csv=csv)
    meta = json.loads((out / "export_meta.json").read_text())
    typer.echo(
        f"wrote {out.relative_to(config.ROOT)}  (season {meta['season']}, as of {meta['as_of']})"
    )
    for k, n in meta["rows"].items():
        typer.echo(f"  {k:20s} {n:>10,} rows")
    typer.echo("  context/             deploys, experiments, campaigns, vendor incidents, notes")
    typer.echo("  answer_key.yaml      planted + natural incidents (used only for scoring)")


@app.command()
def demo(
    dataset: Annotated[str, typer.Option(help="dataset to run on")] = "fintech-demo",
    export: Annotated[bool, typer.Option(help="write runs + report to the web app")] = True,
    regenerate: Annotated[bool, typer.Option(help="rebuild the raw export first")] = False,
) -> None:
    """End to end on raw files: (generate) -> ingest -> scan -> investigate -> score -> export."""
    from kf.datasets import base
    from kf.datasets import demo as dm

    ingest_fn, metrics = _adapter(dataset)
    raw = RAW_DIR / dataset
    if dataset == "fintech-demo" and (regenerate or not (raw / "export_meta.json").exists()):
        from kf.datasets import fintech_demo

        typer.echo("1/5 generating raw warehouse export ...")
        fintech_demo.export()
    typer.echo("2/5 ingesting raw tables into daily cubes (DuckDB) ...")
    try:
        ds = ingest_fn(raw)
    except FileNotFoundError as e:
        typer.echo(str(e), err=True)
        raise typer.Exit(1) from e
    ds.save(config.CUBES_DIR)
    ds = base.load(dataset, config.CUBES_DIR)
    typer.echo("3/5 scanning every day and investigating each alert ...")
    key = raw / "answer_key.yaml"
    rep, records = dm.run_demo(ds, metrics, key if key.exists() else None)
    path = dm.write(rep, config.EVAL_DIR / "reports")
    typer.echo(f"4/5 report: {path.relative_to(config.ROOT)} (+ .md)")
    if export:
        runs = config.ROOT / "web" / "public" / "runs"
        for r in records:
            _export_run(runs, r)
        evals = config.ROOT / "web" / "public" / "evals"
        evals.mkdir(parents=True, exist_ok=True)
        shutil.copy(path, evals / f"demo_{dataset}.json")
        typer.echo(f"5/5 exported {len(records)} runs to web/public/runs")
    typer.echo("")
    typer.echo(dm.markdown(rep))
    s = rep["summary"]
    if s["linter_violations"] or not s["memo_fidelity"]:
        typer.echo("HARD GATE FAILED: linter violations or memo fidelity", err=True)
        raise typer.Exit(1)


GALLERY = [
    "S01_ios_sdk_loss_7_3",
    "S04_android_kyc_crash_5_4",
    "S29_distractor_deploy_vendor",
    "S07_paid_social_burst_uk",
    "S09_bin4_3ds_failure",
    "S11_prepayday_51_mar",
    "S15_late_partition_client_events",
    "S24_crash_plus_vendor",
]


@app.command(name="export-demo")
def export_demo(out: Path = config.ROOT / "web" / "public") -> None:
    """Write static run JSON for the web demo (web/public/runs, web/public/evals)."""
    from kf.eval.runner import evaluate, run_one
    from kf.generator import world as W
    from kf.inject.schema import load_scenario

    runs = out / "runs"
    evals = out / "evals"
    # Keep exported real-data runs (kf analyze --export); rebuild the synthetic gallery.
    keep = []
    if (runs / "index.json").exists():
        keep = [e for e in json.loads((runs / "index.json").read_text()) if e.get("source")
                not in (None, "synthetic")]  # fmt: skip
    if runs.exists():
        for p in runs.glob("*.json"):
            if p.stem not in {e["id"] for e in keep}:
                p.unlink()
    runs.mkdir(parents=True, exist_ok=True)
    evals.mkdir(parents=True, exist_ok=True)
    base = W.build_base(int(config.generator_config()["seed"]))
    index = []
    for sid in GALLERY:
        sc = load_scenario(config.SCENARIO_DIR / "dev" / f"{sid}.yaml")
        rec = run_one(base, sc, "deterministic")
        (runs / f"{sid}.json").write_text(rec.model_dump_json())
        index.append(_index_entry(rec))
    (runs / "index.json").write_text(json.dumps(index + keep, indent=1))
    reports = sorted((config.EVAL_DIR / "reports").glob("dev_*.json"))
    if not reports:
        evaluate("dev", ["deterministic"])
        reports = sorted((config.EVAL_DIR / "reports").glob("dev_*.json"))
    shutil.copy(reports[-1], evals / "dev.json")
    hold = sorted((config.EVAL_DIR / "reports").glob("holdout_*.json"))
    if hold:
        shutil.copy(hold[-1], evals / "holdout.json")
    elif (evals / "holdout.json").exists():
        (evals / "holdout.json").unlink()
    cal = config.EVAL_DIR / "reports" / "calibration.json"
    if cal.exists():
        shutil.copy(cal, evals / "calibration.json")
    typer.echo(f"exported {len(index)} runs and eval reports to {out}")


if __name__ == "__main__":
    app()
