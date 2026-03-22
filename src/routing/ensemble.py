"""Ensemble weighter: blends signals from multiple specialists.

Mathematical framework:
    signal_blend = sum(w_i * signal_i) / sum(w_i)

    where w_i = recent_win_rate_i * (1 - model_uncertainty_i)

Conflict resolution:
  - If all specialists agree on direction: blend sizes, take highest confidence price
  - If specialists disagree (BUY vs SELL): take higher-weight specialist only
    if its weight exceeds CONFLICT_DOMINANCE_THRESHOLD; otherwise abstain
  - If only one specialist fires: pass through directly

Anti-overtrading: if multiple models fire on the same symbol within
DEDUP_WINDOW_MS, only the first (highest-weight) signal passes.
"""

from __future__ import annotations

from decimal import Decimal

from src.core.types import NormalizedTick, Side, Signal
from src.routing.model_router import ModelRouter

CONFLICT_DOMINANCE_THRESHOLD = 1.5   # winning model weight must be 1.5x the loser's
DEDUP_WINDOW_MS = 5_000               # 5 seconds: suppress duplicate signals per symbol
MIN_ENSEMBLE_CONFIDENCE = 0.55        # blended confidence must exceed this


class EnsembleWeighter:
    """
    Optional layer on top of ModelRouter.

    Usage:
      - Single-model path: route → specialist → signal (no blending needed)
      - Multi-model path: query N specialists, call blend(), get one Signal
    """

    def __init__(self, router: ModelRouter) -> None:
        self._router = router
        self._last_signal_ms: dict[str, int] = {}  # symbol → last emit timestamp

    def blend(
        self,
        tick: NormalizedTick,
        signals: list[Signal],
    ) -> Signal | None:
        """
        Merge signals from multiple specialists into one.
        Returns None to abstain.
        """
        if not signals:
            return None

        # Dedup guard: suppress if we just emitted a signal for this symbol
        now_ms = tick.timestamp_ms
        last = self._last_signal_ms.get(tick.symbol, 0)
        if now_ms - last < DEDUP_WINDOW_MS:
            return None

        if len(signals) == 1:
            sig = signals[0]
            if sig.confidence >= MIN_ENSEMBLE_CONFIDENCE:
                self._last_signal_ms[tick.symbol] = now_ms
                return sig
            return None

        # Compute weights
        weights = [_weight(s, self._router) for s in signals]
        total_w = sum(weights)
        if total_w == 0:
            return None

        # Check for directional conflict
        sides = {s.side for s in signals}
        if len(sides) > 1:
            result = _resolve_conflict(signals, weights, tick, self._router)
            if result is not None:
                self._last_signal_ms[tick.symbol] = now_ms
            return result

        # All agree on direction — blend
        blended_confidence = sum(w * s.confidence for w, s in zip(weights, signals)) / total_w
        blended_size = sum(w * float(s.size_suggestion) for w, s in zip(weights, signals)) / total_w
        best = max(zip(weights, signals), key=lambda ws: ws[0])[1]

        if blended_confidence < MIN_ENSEMBLE_CONFIDENCE:
            return None

        self._last_signal_ms[tick.symbol] = now_ms
        return Signal(
            strategy_name=f"ensemble[{','.join(s.strategy_name for s in signals)}]",
            venue=best.venue,
            symbol=best.symbol,
            side=best.side,
            confidence=blended_confidence,
            target_price=best.target_price,
            size_suggestion=Decimal(str(round(blended_size, 4))),
            reason=f"ensemble blend n={len(signals)}",
            timestamp_ms=now_ms,
            model_uncertainty=sum(w * s.model_uncertainty for w, s in zip(weights, signals)) / total_w,
            regime=best.regime,
            category=best.category,
        )


def _weight(signal: Signal, router: ModelRouter) -> float:
    perf = router.get_performance(signal.strategy_name)
    win_rate = perf.win_rate if perf else 0.5
    certainty = 1.0 - signal.model_uncertainty
    return max(win_rate * certainty, 0.01)


def _resolve_conflict(
    signals: list[Signal],
    weights: list[float],
    tick: NormalizedTick,
    router: ModelRouter,
) -> Signal | None:
    """Conflict: some BUY, some SELL. Only pass if one side dominates."""
    buy_w = sum(w for w, s in zip(weights, signals) if s.side == Side.BUY)
    sell_w = sum(w for w, s in zip(weights, signals) if s.side == Side.SELL)

    if buy_w == 0 or sell_w == 0:
        return None  # shouldn't happen

    ratio = max(buy_w, sell_w) / min(buy_w, sell_w)
    if ratio < CONFLICT_DOMINANCE_THRESHOLD:
        return None  # too close to call → abstain

    winning_side = Side.BUY if buy_w > sell_w else Side.SELL
    winning_signals = [s for s in signals if s.side == winning_side]
    winning_weights = [w for w, s in zip(weights, signals) if s.side == winning_side]
    total_w = sum(winning_weights)

    blended_confidence = sum(w * s.confidence for w, s in zip(winning_weights, winning_signals)) / total_w
    blended_size = sum(w * float(s.size_suggestion) for w, s in zip(winning_weights, winning_signals)) / total_w
    best = max(zip(winning_weights, winning_signals), key=lambda ws: ws[0])[1]

    if blended_confidence < MIN_ENSEMBLE_CONFIDENCE:
        return None

    return Signal(
        strategy_name=f"ensemble_conflict_resolved[{winning_side.value}]",
        venue=best.venue,
        symbol=best.symbol,
        side=winning_side,
        confidence=blended_confidence,
        target_price=best.target_price,
        size_suggestion=Decimal(str(round(blended_size, 4))),
        reason=f"conflict resolved: {winning_side.value} ratio={ratio:.2f}",
        timestamp_ms=tick.timestamp_ms,
        model_uncertainty=best.model_uncertainty,
        regime=best.regime,
        category=best.category,
    )
