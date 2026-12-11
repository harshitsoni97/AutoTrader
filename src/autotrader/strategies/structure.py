"""Price-based market structure — market-agnostic support/resistance from bars alone.

The universal version of the "levels matter" idea. Option-chain OI walls (India) are one
way to see support/resistance, but they need a deep, free options market — which the UK
(T212 cash equity, thin single-stock options, no free chain feed) does not have. This
derives the same kind of levels from PRICE: recent swing highs (resistance), swing lows
(support), and nearby round numbers. Pure, needs only OHLC bars — so it works on Yahoo
(UK) and Upstox (India) alike, and on India it can be cross-checked against the OI walls.

A swing high is a bar whose high is the local max over +/- `wing` bars; a swing low the
local min. Nearest resistance = lowest swing-high above spot; nearest support = highest
swing-low below spot. Round levels are the nearest "clean" numbers (a reversion/again
magnet traders watch). Levels are None when not determinable.
"""

from __future__ import annotations


def _swings(bars: list[dict], wing: int) -> tuple[list[float], list[float]]:
    """Return (swing_highs, swing_lows) — local extrema with `wing` bars on each side."""
    highs = [float(b.get("high", b.get("close", 0)) or 0) for b in bars]
    lows = [float(b.get("low", b.get("close", 0)) or 0) for b in bars]
    sh, sl = [], []
    for i in range(wing, len(bars) - wing):
        window_h = highs[i - wing:i + wing + 1]
        window_l = lows[i - wing:i + wing + 1]
        if highs[i] == max(window_h) and window_h.count(highs[i]) == 1:
            sh.append(highs[i])
        if lows[i] == min(window_l) and window_l.count(lows[i]) == 1:
            sl.append(lows[i])
    return sh, sl


def _round_levels(spot: float) -> tuple[float | None, float | None]:
    """Nearest round-number support/resistance. Step scales with price magnitude."""
    if spot <= 0:
        return None, None
    if spot < 100:
        step = 5
    elif spot < 1000:
        step = 50
    elif spot < 10000:
        step = 100
    else:
        step = 500
    below = (int(spot // step)) * step
    above = below + step
    return (float(below) if below < spot else float(below - step),
            float(above) if above > spot else float(above + step))


def price_structure(bars: list[dict], spot: float, wing: int = 3, lookback: int = 80) -> dict:
    """Nearest price-based support/resistance for `spot`. Pure; levels None if unknown.

    {support, resistance, round_support, round_resistance, recent_high, recent_low,
     n_swing_highs, n_swing_lows}. Resistance = lowest swing-high ABOVE spot; support =
     highest swing-low BELOW spot.
    """
    out = {"support": None, "resistance": None, "round_support": None,
           "round_resistance": None, "recent_high": None, "recent_low": None,
           "n_swing_highs": 0, "n_swing_lows": 0}
    if not bars or spot <= 0:
        return out
    bars = bars[-lookback:] if len(bars) > lookback else bars
    if len(bars) < 2 * wing + 2:
        return out

    sh, sl = _swings(bars, wing)
    out["n_swing_highs"], out["n_swing_lows"] = len(sh), len(sl)

    above = [h for h in sh if h > spot]
    below = [l for l in sl if l < spot]
    if above:
        out["resistance"] = round(min(above), 2)
    if below:
        out["support"] = round(max(below), 2)

    out["round_support"], out["round_resistance"] = _round_levels(spot)
    out["recent_high"] = round(max(float(b.get("high", b.get("close", 0)) or 0) for b in bars), 2)
    out["recent_low"] = round(min(float(b.get("low", b.get("close", 0)) or 0) for b in bars), 2)
    return out
