"""Tests for RegimeDetector."""

from __future__ import annotations

import math
import random
from decimal import Decimal

import pytest

from src.routing.regime_detector import (
    RegimeDetector,
    NEAR_RESOLUTION_HOURS,
    VOL_HIGH_THRESH,
    SPREAD_EFFICIENT,
    VOL_RANK_EFFICIENT,
    SHORT_HORIZON_HOURS,
    LONG_HORIZON_HOURS,
    HURST_MIN_SAMPLES,
    _hurst_exponent,
    _classify_horizon,
)
from src.core.types import MarketRegime, NormalizedTick, TimeHorizon
from collections import deque


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_tick(
    symbol: str = "ETH-YES",
    bid: float = 0.49,
    ask: float = 0.51,
    mid: float = 0.50,
    volume_24h: float | None = 100_000.0,
    resolution_ms: int | None = None,
    timestamp_ms: int = 0,
) -> NormalizedTick:
    return NormalizedTick(
        venue="polymarket",
        symbol=symbol,
        bid=Decimal(str(bid)),
        ask=Decimal(str(ask)),
        mid=Decimal(str(mid)),
        bid_size=Decimal("1000"),
        ask_size=Decimal("1000"),
        timestamp_ms=timestamp_ms,
        volume_24h=Decimal(str(volume_24h)) if volume_24h is not None else None,
        resolution_timestamp_ms=resolution_ms,
    )


def _feed_prices(detector: RegimeDetector, symbol: str, prices: list[float], base_ts: int = 0) -> None:
    """Feed a sequence of prices into the detector."""
    for i, price in enumerate(prices):
        spread = price * 0.002
        tick = _make_tick(
            symbol=symbol,
            bid=price - spread,
            ask=price + spread,
            mid=price,
            timestamp_ms=base_ts + i * 60_000,
        )
        detector.detect(tick)


# ---------------------------------------------------------------------------
# Regime: NEAR_RESOLUTION
# ---------------------------------------------------------------------------

class TestNearResolution:
    def test_triggered_when_less_than_one_hour_left(self):
        detector = RegimeDetector()
        now_ms = 10_000_000
        # resolution is 30 minutes away
        resolution_ms = now_ms + int(0.5 * 3_600_000)
        tick = _make_tick(
            resolution_ms=resolution_ms,
            timestamp_ms=now_ms,
        )
        ctx = detector.detect(tick)
        assert ctx.regime == MarketRegime.NEAR_RESOLUTION

    def test_not_triggered_when_more_than_one_hour_left(self):
        detector = RegimeDetector()
        now_ms = 10_000_000
        # resolution is 2 hours away
        resolution_ms = now_ms + int(2.0 * 3_600_000)
        tick = _make_tick(
            resolution_ms=resolution_ms,
            timestamp_ms=now_ms,
        )
        ctx = detector.detect(tick)
        assert ctx.regime != MarketRegime.NEAR_RESOLUTION

    def test_hours_to_resolution_stored_correctly(self):
        detector = RegimeDetector()
        now_ms = 0
        resolution_ms = int(0.4 * 3_600_000)
        tick = _make_tick(resolution_ms=resolution_ms, timestamp_ms=now_ms)
        ctx = detector.detect(tick)
        assert ctx.hours_to_resolution == pytest.approx(0.4, abs=1e-6)


# ---------------------------------------------------------------------------
# Regime: HIGH_VOLATILITY
# ---------------------------------------------------------------------------

class TestHighVolatility:
    def _make_volatile_prices(self, n: int = 40, vol: float = 0.12) -> list[float]:
        """Generate prices with known log-return std."""
        random.seed(42)
        prices = [0.5]
        for _ in range(n - 1):
            ret = random.gauss(0, vol)
            prices.append(prices[-1] * math.exp(ret))
        return prices

    def test_triggered_when_realized_vol_exceeds_threshold(self):
        detector = RegimeDetector()
        prices = self._make_volatile_prices(n=40, vol=0.15)
        symbol = "VOL-YES"
        # Feed all but last tick
        _feed_prices(detector, symbol, prices[:-1])
        # Final tick has resolution far away so only vol drives regime
        last = prices[-1]
        spread = last * 0.002
        tick = _make_tick(
            symbol=symbol,
            bid=last - spread,
            ask=last + spread,
            mid=last,
            resolution_ms=None,
        )
        ctx = detector.detect(tick)
        assert ctx.realized_vol_1h > VOL_HIGH_THRESH
        assert ctx.regime == MarketRegime.HIGH_VOLATILITY

    def test_not_triggered_when_vol_is_low(self):
        detector = RegimeDetector()
        symbol = "STABLE-YES"
        # Flat prices → nearly zero vol
        prices = [0.5] * 40
        _feed_prices(detector, symbol, prices[:-1])
        last = 0.5
        tick = _make_tick(symbol=symbol, bid=0.499, ask=0.501, mid=last)
        ctx = detector.detect(tick)
        assert ctx.realized_vol_1h < VOL_HIGH_THRESH


# ---------------------------------------------------------------------------
# Regime: EFFICIENT
# ---------------------------------------------------------------------------

class TestEfficient:
    def test_triggered_when_tight_spread_and_high_volume(self):
        detector = RegimeDetector()
        symbol = "EFF-YES"
        # Pre-populate volume history with low values so current vol ranks high
        for i in range(50):
            tick = _make_tick(
                symbol=symbol,
                bid=0.499,
                ask=0.501,
                mid=0.5,
                volume_24h=float(i + 1) * 100,
                timestamp_ms=i * 60_000,
            )
            detector.detect(tick)

        # Final tick: tight spread + very high volume
        tick = _make_tick(
            symbol=symbol,
            bid=0.499,
            ask=0.501,   # spread = 0.002 / 0.5 = 0.004 < SPREAD_EFFICIENT=0.015
            mid=0.5,
            volume_24h=999_999.0,  # above all history → volume_rank > VOL_RANK_EFFICIENT
        )
        ctx = detector.detect(tick)
        assert ctx.spread_pct < SPREAD_EFFICIENT
        assert ctx.volume_rank > VOL_RANK_EFFICIENT
        assert ctx.regime == MarketRegime.EFFICIENT

    def test_not_triggered_when_spread_is_wide(self):
        detector = RegimeDetector()
        symbol = "WIDE-YES"
        tick = _make_tick(symbol=symbol, bid=0.45, ask=0.55, mid=0.5, volume_24h=999_999.0)
        ctx = detector.detect(tick)
        assert ctx.regime != MarketRegime.EFFICIENT


# ---------------------------------------------------------------------------
# _hurst_exponent
# ---------------------------------------------------------------------------

class TestHurstExponent:
    def _make_deque(self, prices: list[float]) -> deque:
        d: deque = deque(prices)
        return d

    def test_returns_half_for_insufficient_data(self):
        buf: deque = deque([0.5, 0.6])
        assert _hurst_exponent(buf) == pytest.approx(0.5)

    def test_approx_half_for_random_walk(self):
        random.seed(0)
        prices = [1.0]
        for _ in range(100):
            prices.append(prices[-1] * math.exp(random.gauss(0, 0.01)))
        buf = self._make_deque(prices)
        h = _hurst_exponent(buf)
        # Random walk should be near 0.5; allow generous tolerance
        assert 0.2 <= h <= 0.8

    def test_greater_than_half_for_trending_data(self):
        # Strictly monotone uptrend → strong persistence
        prices = [1.0 + i * 0.01 for i in range(60)]
        buf = self._make_deque(prices)
        h = _hurst_exponent(buf)
        assert h > 0.5


# ---------------------------------------------------------------------------
# _classify_horizon
# ---------------------------------------------------------------------------

class TestClassifyHorizon:
    def test_short_at_zero_hours(self):
        assert _classify_horizon(0.0) == TimeHorizon.SHORT

    def test_short_at_exactly_threshold(self):
        assert _classify_horizon(SHORT_HORIZON_HOURS) == TimeHorizon.SHORT

    def test_medium_just_above_short_threshold(self):
        assert _classify_horizon(SHORT_HORIZON_HOURS + 1) == TimeHorizon.MEDIUM

    def test_medium_at_long_threshold(self):
        assert _classify_horizon(LONG_HORIZON_HOURS) == TimeHorizon.MEDIUM

    def test_long_above_long_threshold(self):
        assert _classify_horizon(LONG_HORIZON_HOURS + 1) == TimeHorizon.LONG

    def test_long_for_infinite(self):
        assert _classify_horizon(float("inf")) == TimeHorizon.LONG
