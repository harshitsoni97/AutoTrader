"""Sector momentum v2 — robust long-only sector rotation (replaces the stale-sector rank).

Why v2: the old SectorRotationAgent scored sectors on 0.5*5d + 0.3*1d returns — SHORT
horizons, where the empirical effect is short-term REVERSAL, not momentum. So it bought
the sector that popped yesterday right as it mean-reverted (the 7/31 WIPRO/IT loss: IT led
one day, ranked top, reversed the next). Academic momentum works at 1-6 MONTHS and is
contaminated by the most recent week, which is why the classic signal SKIPS it (12-1).

v2 ranks sectors on blended multi-month momentum (1/3/6-month returns), SKIPPING the most
recent `skip` days, and applies a trend filter: a sector must be above its own moving
average to be eligible (don't rotate into a longer-term 'leader' that's now in a downtrend).
Cross-sectional: returns are z-scored ACROSS sectors so the ranking is relative.

Pure, market-agnostic: takes {sector: [daily_closes]} (NSE sector indices, or UK proxies).
"""

from __future__ import annotations


def _ret(closes: list[float], lookback: int, skip: int) -> float | None:
    """Return over `lookback` days ending `skip` days before the last bar (skip recent week)."""
    if len(closes) < lookback + skip + 1:
        return None
    end = closes[-1 - skip]
    start = closes[-1 - skip - lookback]
    return (end / start - 1) if start > 0 else None


def _above_ma(closes: list[float], ma_period: int) -> bool | None:
    if len(closes) < ma_period:
        return None
    return closes[-1] > sum(closes[-ma_period:]) / ma_period


def _zscores(vals: dict[str, float]) -> dict[str, float]:
    if not vals:
        return {}
    xs = list(vals.values())
    mean = sum(xs) / len(xs)
    var = sum((x - mean) ** 2 for x in xs) / len(xs)
    sd = var ** 0.5
    if sd == 0:
        return {k: 0.0 for k in vals}
    return {k: (v - mean) / sd for k, v in vals.items()}


def rank_sectors(sector_closes: dict[str, list[float]], skip: int = 5,
                 lookbacks: tuple[int, ...] = (21, 63, 126), ma_period: int = 50,
                 top_n: int = 3) -> dict:
    """Rank sectors by blended, trend-filtered multi-month momentum. Pure.

    Returns {ranking: [(sector, score, eligible)], top_sectors: [names], scores: {..}}.
    `ranking` is sorted best-first among ELIGIBLE sectors (above MA); ineligible sectors
    are listed after with eligible=False and never enter top_sectors.
    """
    # Per-lookback return, per sector.
    per_lb: dict[int, dict[str, float]] = {}
    for lb in lookbacks:
        d = {}
        for sec, closes in sector_closes.items():
            r = _ret(closes, lb, skip)
            if r is not None:
                d[sec] = r
        per_lb[lb] = d

    # Blend = average of cross-sectional z-scores across the available lookbacks.
    blended: dict[str, list[float]] = {}
    for lb, rets in per_lb.items():
        for sec, z in _zscores(rets).items():
            blended.setdefault(sec, []).append(z)
    scores = {sec: round(sum(zs) / len(zs), 4) for sec, zs in blended.items() if zs}

    # Trend filter: eligible only if above its own MA (and has a score).
    eligible = {}
    for sec in scores:
        above = _above_ma(sector_closes.get(sec, []), ma_period)
        eligible[sec] = bool(above) if above is not None else False

    ranked = sorted(scores.items(), key=lambda kv: kv[1], reverse=True)
    ranking = [(sec, sc, eligible.get(sec, False)) for sec, sc in ranked]
    top_sectors = [sec for sec, sc, el in ranking if el][:top_n]
    return {"ranking": ranking, "top_sectors": top_sectors, "scores": scores,
            "eligible": eligible, "skip": skip, "lookbacks": list(lookbacks)}
