"""Client/server reconciliation (SPEC §6.4)."""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np

from kf.engine_config import cfg


def gap(client: float, server: float) -> float:
    """g = 1 - client/server."""
    return 1.0 - client / server if server > 0 else float("nan")


@dataclass
class SegmentExcess:
    key: tuple[str, ...]
    server: float
    client: float
    excess: float


@dataclass
class ReconcileStats:
    gap: float
    gap_mean: float
    gap_sigma: float
    gap_excess_sigmas: float
    gap_flag: bool
    top_segment: tuple[str, ...] | None
    top_share: float
    concentrated: bool
    flag: bool
    segments: list[SegmentExcess]


def reconcile(
    gaps_hist: Sequence[float],
    client_d: float,
    server_d: float,
    seg_rows: Sequence[tuple[tuple[str, ...], float, float]],
) -> ReconcileStats:
    """gaps_hist: trailing daily gaps; seg_rows: (segment key, client, server) on day d."""
    c = cfg()["reconcile"]
    hist = np.array([g for g in gaps_hist if not math.isnan(g)], dtype=float)
    gbar = float(hist.mean()) if hist.size else float("nan")
    sg = float(hist.std(ddof=1)) if hist.size > 1 else float("nan")
    g = gap(client_d, server_d)
    exc_sig = (g - gbar) / sg if sg and not math.isnan(sg) else float("nan")
    gap_flag = bool(not math.isnan(exc_sig) and exc_sig > float(c["gap_sigmas"]))
    segs = [
        SegmentExcess(
            key=k, server=s, client=cl, excess=(s - cl) - s * (0.0 if math.isnan(gbar) else gbar)
        )
        for k, cl, s in seg_rows
    ]
    total = sum(x.excess for x in segs)
    top = max(segs, key=lambda x: x.excess) if segs else None
    share = top.excess / total if top and total > 0 else 0.0
    conc = share >= float(c["concentration"])
    return ReconcileStats(
        gap=g,
        gap_mean=gbar,
        gap_sigma=sg,
        gap_excess_sigmas=exc_sig,
        gap_flag=gap_flag,
        top_segment=top.key if top else None,
        top_share=share,
        concentrated=conc,
        flag=gap_flag and conc,
        segments=sorted(segs, key=lambda x: -x.excess),
    )
