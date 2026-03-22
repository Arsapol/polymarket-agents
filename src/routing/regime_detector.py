"""Regime detector: computes MarketContext from a NormalizedTick.

Runs once per tick before the model router. All math is stateless except
for the rolling price buffer, which is kept per-symbol.

Regime classification logic:
  NEAR_RESOLUTION  → hours_to_resolution < 1
  HIGH_VOLATILITY  → realized_vol_1h > VOL_HIGH_THRESH
  EFFICIENT        → spread_pct < SPREAD_EFFICIENT and volume_rank > VOL_RANK_EFFICIENT
  INEFFICIENT      → spread_pct > SPREAD_INEFFICIENT
  LOW_VOLATILITY   → default (mean-reversion candidate)
"""

from __future__ import annotations

import math
from collections import deque

from src.core.types import (
    MarketCategory,
    MarketContext,
    MarketRegime,
    NormalizedTick,
    TimeHorizon,
)

# ── Thresholds (tune per category if needed) ──────────────────────────────────
VOL_HIGH_THRESH = 0.08          # 8% realized vol → high-vol regime
SPREAD_EFFICIENT = 0.015        # <1.5% spread + high volume → efficient
SPREAD_INEFFICIENT = 0.06       # >6% spread → inefficient
VOL_RANK_EFFICIENT = 0.70       # top 30% by volume → efficient
NEAR_RESOLUTION_HOURS = 1.0     # < 1 hour left → convergence regime
SHORT_HORIZON_HOURS = 24.0
LONG_HORIZON_HOURS = 168.0      # 7 days

PRICE_BUFFER_SIZE = 60          # last 60 ticks for rolling stats (~1h at 1-min ticks)
HURST_MIN_SAMPLES = 20


class RegimeDetector:
    """Stateful per-symbol regime detector. Thread-safe only for single-threaded use."""

    def __init__(self) -> None:
        self._price_buffers: dict[str, deque[float]] = {}
        self._volume_history: dict[str, deque[float]] = {}

    def detect(self, tick: NormalizedTick) -> MarketContext:
        key = tick.symbol
        buf = self._price_buffers.setdefault(key, deque(maxlen=PRICE_BUFFER_SIZE))
        buf.append(float(tick.mid))

        vol_buf = self._volume_history.setdefault(key, deque(maxlen=500))
        current_vol = float(tick.volume_24h or 0)

        spread_pct = float(tick.ask - tick.bid) / float(tick.mid) if tick.mid > 0 else 0.0
        realized_vol = _realized_vol(buf)
        hurst = _hurst_exponent(buf)
        volume_rank = _volume_rank(current_vol, vol_buf)  # rank against existing history
        if tick.volume_24h is not None:
            vol_buf.append(current_vol)  # then add to history
        hours_to_res = _hours_to_resolution(tick.resolution_timestamp_ms, tick.timestamp_ms)
        category = tick.category or MarketCategory.OTHER
        time_horizon = _classify_horizon(hours_to_res)
        regime = _classify_regime(
            hours_to_res, realized_vol, spread_pct, volume_rank
        )

        return MarketContext(
            symbol=tick.symbol,
            category=category,
            regime=regime,
            time_horizon=time_horizon,
            spread_pct=spread_pct,
            hurst_exponent=hurst,
            realized_vol_1h=realized_vol,
            volume_rank=volume_rank,
            hours_to_resolution=hours_to_res,
        )


# ── Pure math helpers ─────────────────────────────────────────────────────────

def _realized_vol(prices: deque[float]) -> float:
    if len(prices) < 2:
        return 0.0
    log_returns = [
        math.log(prices[i] / prices[i - 1])
        for i in range(1, len(prices))
        if prices[i - 1] > 0 and prices[i] > 0
    ]
    if not log_returns:
        return 0.0
    mean = sum(log_returns) / len(log_returns)
    variance = sum((r - mean) ** 2 for r in log_returns) / len(log_returns)
    return math.sqrt(variance)  # per-tick realized vol, stationary


def _hurst_exponent(prices: deque[float]) -> float:
    """R/S analysis Hurst estimator on log returns. Returns 0.5 if insufficient data."""
    price_list = list(prices)
    if len(price_list) < 2:
        return 0.5
    log_returns = [
        math.log(price_list[i + 1] / price_list[i])
        for i in range(len(price_list) - 1)
        if price_list[i] > 0
    ]
    n = len(log_returns)
    if n < HURST_MIN_SAMPLES:
        return 0.5
    mean = sum(log_returns) / n
    deviations = [x - mean for x in log_returns]
    cumdev = [sum(deviations[:i+1]) for i in range(n)]
    r = max(cumdev) - min(cumdev)
    s = math.sqrt(sum(d**2 for d in deviations) / n) or 1e-10
    rs = r / s
    return math.log(rs) / math.log(n) if rs > 0 else 0.5


def _volume_rank(current_vol: float, history: deque[float]) -> float:
    if len(history) < 2:
        return 0.5
    below = sum(1 for v in history if v <= current_vol)
    return below / len(history)


def _hours_to_resolution(resolution_ms: int | None, now_ms: int) -> float:
    if resolution_ms is None:
        return float("inf")
    return max(0.0, (resolution_ms - now_ms) / 3_600_000.0)


def _classify_horizon(hours: float) -> TimeHorizon:
    if hours <= SHORT_HORIZON_HOURS:
        return TimeHorizon.SHORT
    if hours <= LONG_HORIZON_HOURS:
        return TimeHorizon.MEDIUM
    return TimeHorizon.LONG


def _classify_regime(
    hours_to_res: float,
    realized_vol: float,
    spread_pct: float,
    volume_rank: float,
) -> MarketRegime:
    if hours_to_res < NEAR_RESOLUTION_HOURS:
        return MarketRegime.NEAR_RESOLUTION
    if realized_vol > VOL_HIGH_THRESH:
        return MarketRegime.HIGH_VOLATILITY
    if spread_pct < SPREAD_EFFICIENT and volume_rank > VOL_RANK_EFFICIENT:
        return MarketRegime.EFFICIENT
    if spread_pct > SPREAD_INEFFICIENT:
        return MarketRegime.INEFFICIENT
    return MarketRegime.LOW_VOLATILITY
