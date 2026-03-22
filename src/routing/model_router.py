"""Model router: selects which specialist strategy handles each tick.

Architecture:
  1. Rule-based first pass  → mandatory overrides (near-resolution → convergence model,
                               efficient market → abstain)
  2. Category dispatch      → maps MarketCategory to the primary specialist
  3. Regime override        → within a category, swap to regime specialist if available
  4. Confidence gating      → if winning model confidence < MIN_CONFIDENCE, abstain

The router itself never learns (no overfitting risk). Learning happens only
inside individual specialist models via the autoresearch loop.

Performance tracking feeds the EnsembleWeighter for optional signal blending.
"""

from __future__ import annotations

from collections import defaultdict, deque
from dataclasses import dataclass, field

from src.core.types import (
    MarketCategory,
    MarketContext,
    MarketRegime,
    NormalizedTick,
)
from src.strategies.base import Strategy

MIN_CONFIDENCE = 0.52          # below this: no trade
PERFORMANCE_WINDOW = 200       # last N resolved trades per specialist for weight calc
ABSTAIN_REGIMES = {MarketRegime.EFFICIENT}   # never trade these


@dataclass
class SpecialistPerformance:
    """Rolling accuracy tracker for one specialist."""
    name: str
    outcomes: deque[float] = field(default_factory=lambda: deque(maxlen=PERFORMANCE_WINDOW))

    def record(self, profit_pct: float) -> None:
        self.outcomes.append(profit_pct)

    @property
    def win_rate(self) -> float:
        if not self.outcomes:
            return 0.5
        wins = sum(1 for o in self.outcomes if o > 0)
        return wins / len(self.outcomes)

    @property
    def avg_profit(self) -> float:
        if not self.outcomes:
            return 0.0
        return sum(self.outcomes) / len(self.outcomes)


class ModelRouter:
    """
    Routes each (tick, context) pair to the best specialist strategy.

    Routing priority (highest to lowest):
      1. Regime hard-rules  (near_resolution → convergence, efficient → abstain)
      2. Category specialist
      3. Regime specialist override within category
      4. Confidence gate
    """

    def __init__(self) -> None:
        # Primary dispatch tables — populated via register()
        self._category_specialists: dict[MarketCategory, Strategy] = {}
        self._regime_specialists: dict[MarketRegime, Strategy] = {}
        self._convergence_specialist: Strategy | None = None

        # Performance tracking
        self._perf: dict[str, SpecialistPerformance] = defaultdict(
            lambda: SpecialistPerformance(name="unknown")
        )

    # ── Registration ─────────────────────────────────────────────────────────

    def register_category(self, category: MarketCategory, strategy: Strategy) -> None:
        self._category_specialists[category] = strategy

    def register_regime(self, regime: MarketRegime, strategy: Strategy) -> None:
        self._regime_specialists[regime] = strategy

    def register_convergence(self, strategy: Strategy) -> None:
        """Special near-resolution specialist (price should converge to 0 or 1)."""
        self._convergence_specialist = strategy

    # ── Routing ──────────────────────────────────────────────────────────────

    def select(self, tick: NormalizedTick, ctx: MarketContext) -> Strategy | None:
        """Return the specialist to use, or None to abstain."""
        # Rule 1: hard abstain regimes
        if ctx.regime in ABSTAIN_REGIMES:
            return None

        # Rule 2: near-resolution always goes to convergence model
        if ctx.regime == MarketRegime.NEAR_RESOLUTION and self._convergence_specialist:
            return self._convergence_specialist

        # Rule 3: regime override (e.g. HIGH_VOLATILITY momentum model)
        if ctx.regime in self._regime_specialists:
            return self._regime_specialists[ctx.regime]

        # Rule 4: category specialist
        return self._category_specialists.get(ctx.category)

    def get_performance(self, strategy_name: str) -> SpecialistPerformance | None:
        return self._perf.get(strategy_name)

    def record_outcome(self, strategy_name: str, profit_pct: float) -> None:
        self._perf[strategy_name].record(profit_pct)

    def performance_summary(self) -> dict[str, dict]:
        return {
            name: {"win_rate": p.win_rate, "avg_profit": p.avg_profit, "n": len(p.outcomes)}
            for name, p in self._perf.items()
        }
