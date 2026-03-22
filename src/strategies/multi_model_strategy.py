"""MultiModelStrategy: the single Strategy subclass the OrderRouter sees.

This is the integration point. It wraps the full routing stack:
  RegimeDetector → ModelRouter → specialist.on_tick() → EnsembleWeighter → Signal

on_tick() flow:
  1. RegimeDetector.detect(tick)          → MarketContext
  2. ModelRouter.select(tick, ctx)        → chosen specialist (or None)
  3. specialist.on_tick(tick)             → Signal | None
  4. (optional) query extra specialists, blend via EnsembleWeighter
  5. Return final Signal | None

The existing OrderRouter, RiskManager, and execution layer are unmodified.
"""

from __future__ import annotations

from src.core.types import MarketContext, NormalizedTick, OrderResult, Signal
from src.routing.ensemble import EnsembleWeighter
from src.routing.model_router import ABSTAIN_REGIMES, ModelRouter
from src.routing.regime_detector import RegimeDetector
from src.strategies.base import Strategy

# Set True to query ALL registered specialists and blend via ensemble.
# Set False for pure routing (one specialist per tick, faster, less noise).
ENSEMBLE_MODE = False


class MultiModelStrategy(Strategy):
    """
    Drop-in replacement for any single Strategy.

    Wire it up exactly as you would wire a single strategy:
        router = OrderRouter(risk_manager)
        router.add_strategy(MultiModelStrategy(model_router, regime_detector))
    """

    def __init__(
        self,
        model_router: ModelRouter,
        regime_detector: RegimeDetector,
        ensemble: EnsembleWeighter | None = None,
    ) -> None:
        self._router = model_router
        self._detector = regime_detector
        self._ensemble = ensemble or EnsembleWeighter(model_router)

    @property
    def name(self) -> str:
        return "multi_model"

    async def on_tick(self, tick: NormalizedTick) -> Signal | None:
        ctx = self._detector.detect(tick)

        if ENSEMBLE_MODE:
            return await self._ensemble_tick(tick, ctx)
        return await self._routed_tick(tick, ctx)

    async def on_fill(self, result: OrderResult) -> None:
        # Propagate fills to all registered specialists so they can
        # update their internal state (inventory, PnL tracking, etc.)
        for specialist in self._all_specialists():
            await specialist.on_fill(result)

    # ── Internal routing paths ────────────────────────────────────────────────

    async def _routed_tick(self, tick: NormalizedTick, ctx: MarketContext) -> Signal | None:
        """Single-specialist path: route → one specialist → signal."""
        specialist = self._router.select(tick, ctx)
        if specialist is None:
            return None
        signal = await specialist.on_tick(tick)
        if signal is None:
            return None
        # Attach routing metadata for downstream logging
        return Signal(
            strategy_name=signal.strategy_name,
            venue=signal.venue,
            symbol=signal.symbol,
            side=signal.side,
            confidence=signal.confidence,
            target_price=signal.target_price,
            size_suggestion=signal.size_suggestion,
            reason=signal.reason,
            timestamp_ms=signal.timestamp_ms,
            model_uncertainty=signal.model_uncertainty,
            regime=ctx.regime,
            category=ctx.category,
        )

    async def _ensemble_tick(self, tick: NormalizedTick, ctx: MarketContext) -> Signal | None:
        """Multi-specialist path: query all relevant specialists, blend."""
        if ctx.regime in ABSTAIN_REGIMES:
            return None
        specialists = self._specialists_for_context(ctx)
        signals: list[Signal] = []
        for specialist in specialists:
            sig = await specialist.on_tick(tick)
            if sig is not None:
                signals.append(sig)
        return self._ensemble.blend(tick, signals)

    def _specialists_for_context(self, ctx: MarketContext) -> list[Strategy]:
        """Return all specialists relevant to this context (for ensemble mode)."""
        candidates: list[Strategy] = []
        cat_spec = self._router._category_specialists.get(ctx.category)
        if cat_spec:
            candidates.append(cat_spec)
        regime_spec = self._router._regime_specialists.get(ctx.regime)
        if regime_spec and regime_spec not in candidates:
            candidates.append(regime_spec)
        return candidates

    def _all_specialists(self) -> list[Strategy]:
        seen: set[int] = set()
        result: list[Strategy] = []
        for s in list(self._router._category_specialists.values()) + list(
            self._router._regime_specialists.values()
        ):
            if id(s) not in seen:
                seen.add(id(s))
                result.append(s)
        if self._router._convergence_specialist:
            s = self._router._convergence_specialist
            if id(s) not in seen:
                seen.add(id(s))
                result.append(s)
        return result
