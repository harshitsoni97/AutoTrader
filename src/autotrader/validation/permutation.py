"""Permutation (shuffled-returns) test — a strategy's edge must vanish on random data.

Borrowed from the awesome-claude-trading '--synthetic' idea, made rigorous. A real edge
exploits genuine price STRUCTURE (trend, mean-reversion, breakouts). If you destroy that
structure — keep each bar's return distribution but shuffle their ORDER — a true edge
should collapse toward zero. If the strategy still looks good on shuffled data, its
"edge" is a distributional artifact or a lookahead/code bug, not real.

Usage: run your backtest on real bars (metric = avg pnl% / trade), then on many
shuffle_bars() series; p_value() = fraction of shuffles that matched or beat the real
metric. p < 0.05 means the real edge is unlikely to come from a structureless series.

Pure, market-agnostic (Upstox or Yahoo bars). The complement to look-ahead/cost guards:
those stop the backtest cheating; this catches an edge that was never there.
"""

from __future__ import annotations

import math
import random


def shuffle_bars(bars: list[dict], seed: int | None = None) -> list[dict]:
    """Rebuild an OHLC series by SHUFFLING the real close-to-close returns.

    Preserves the return distribution (same mean/vol/fat tails) but destroys order —
    trends, momentum, mean-reversion and chart patterns are gone. Reconstructs each bar's
    open/high/low around the new close from that bar's original proportions, so stop/target
    logic still has intrabar ranges to work with.
    """
    closes = [float(b["close"]) for b in bars if b.get("close") and float(b["close"]) > 0]
    if len(closes) < 3:
        return list(bars)
    rets = [math.log(closes[i] / closes[i - 1]) for i in range(1, len(closes))]
    rng = random.Random(seed)
    rng.shuffle(rets)

    # Keep each ORIGINAL bar's high/low/open spread as fractions of its close, so the
    # synthetic bars keep realistic intrabar ranges (just reordered + re-pathed).
    out: list[dict] = []
    px = closes[0]
    first = bars[0]
    out.append({"open": float(first.get("open", px) or px), "high": float(first.get("high", px) or px),
                "low": float(first.get("low", px) or px), "close": px,
                "timestamp": first.get("timestamp", "")})
    for i, r in enumerate(rets, start=1):
        prev = px
        px = prev * math.exp(r)
        src = bars[i] if i < len(bars) else bars[-1]
        sc = float(src.get("close", px) or px) or px
        hi_f = (float(src.get("high", sc) or sc) / sc) if sc else 1.0
        lo_f = (float(src.get("low", sc) or sc) / sc) if sc else 1.0
        op_f = (float(src.get("open", sc) or sc) / sc) if sc else 1.0
        out.append({"open": round(px * op_f, 2), "high": round(px * max(hi_f, 1.0), 2),
                    "low": round(px * min(lo_f, 1.0), 2), "close": round(px, 2),
                    "timestamp": src.get("timestamp", "")})
    return out


def p_value(real_metric: float, shuffled_metrics: list[float]) -> dict:
    """Permutation p-value: P(a structureless series matches/beats the real metric).

    p = (1 + #{shuffled >= real}) / (1 + N)  (add-one, never reports p=0).
    Returns {p_value, n, random_mean, random_best, real, significant(<0.05)}.
    """
    if not shuffled_metrics:
        return {"p_value": 1.0, "n": 0, "significant": False}
    n = len(shuffled_metrics)
    ge = sum(1 for m in shuffled_metrics if m >= real_metric)
    p = (1 + ge) / (1 + n)
    return {
        "p_value": round(p, 4), "n": n,
        "random_mean": round(sum(shuffled_metrics) / n, 4),
        "random_best": round(max(shuffled_metrics), 4),
        "real": round(real_metric, 4),
        "significant": p < 0.05,
    }
