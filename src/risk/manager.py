"""Centralized risk management across all venues and strategies.

The RiskManager is the gatekeeper: every signal must pass through it before
being routed to execution. It enforces position limits, daily loss limits,
drawdown thresholds, concentration limits, consecutive-loss cooldowns,
and a hard kill switch.

Circuit breaker hierarchy: Global > Strategy > Individual trade.
See research/systematic_strategy_risk_analysis.py for full derivations.
"""

from __future__ import annotations

import time
from decimal import Decimal

from src.core.types import Position, RiskLimits, Signal

# Hard kill-switch threshold -- if drawdown exceeds this, ALL trading stops
# and requires manual intervention to resume.
KILL_SWITCH_DRAWDOWN_PCT = Decimal("0.15")

# Maximum consecutive losing trades before entering cooldown
MAX_CONSECUTIVE_LOSSES_DEFAULT = 5


class RiskManager:
    """Unified risk manager. Immutable checks -- never modifies signals."""

    def __init__(self, limits: RiskLimits, starting_capital: Decimal = Decimal("0")) -> None:
        self._limits = limits
        self._positions: dict[str, Position] = {}
        self._daily_pnl: Decimal = Decimal("0")
        # Initialize peak equity from starting capital so drawdown check is active
        # from the first trade, even before set_equity() is called.
        self._peak_equity: Decimal = starting_capital
        self._current_equity: Decimal = starting_capital
        self._consecutive_losses: int = 0
        self._kill_switch_active: bool = False
        self._cooldown_until: float = 0.0  # unix timestamp
        self._daily_breaches: int = 0

    @property
    def is_killed(self) -> bool:
        """True if the kill switch has been triggered (manual reset required)."""
        return self._kill_switch_active

    @property
    def is_in_cooldown(self) -> bool:
        """True if currently in a cooldown period after consecutive losses."""
        return time.time() < self._cooldown_until

    def check_signal(self, signal: Signal) -> tuple[bool, str]:
        """
        Evaluate whether a signal should be approved for execution.
        Returns (approved, reason).
        """
        # 0. Kill switch -- nothing gets through
        if self._kill_switch_active:
            return False, "KILL SWITCH ACTIVE: manual reset required"

        # 0b. Cooldown period after consecutive losses
        if self.is_in_cooldown:
            remaining = int(self._cooldown_until - time.time())
            return False, f"Cooldown active: {remaining}s remaining"

        # 1. Daily loss limit
        if self._daily_pnl < -self._limits.max_daily_loss:
            self._record_breach()
            return False, f"Daily loss limit reached: {self._daily_pnl}"

        # 2. Drawdown checks (requires a non-zero peak to be meaningful)
        if self._peak_equity > Decimal("0"):
            drawdown = (self._peak_equity - self._current_equity) / self._peak_equity

            # 2a. Kill switch -- hard limit checked FIRST so it is never shadowed
            # by the soft-limit branch below.
            if drawdown >= KILL_SWITCH_DRAWDOWN_PCT:
                self._kill_switch_active = True
                return False, (
                    f"KILL SWITCH TRIGGERED: drawdown {drawdown:.1%} >= "
                    f"{KILL_SWITCH_DRAWDOWN_PCT:.0%}. Manual reset required."
                )

            # 2b. Soft daily drawdown limit
            if drawdown > Decimal(str(self._limits.max_drawdown_pct)):
                self._record_breach()
                return False, f"Max drawdown exceeded: {drawdown:.1%}"

        # 3. Consecutive losses -> cooldown
        if self._consecutive_losses >= MAX_CONSECUTIVE_LOSSES_DEFAULT:
            cooldown_sec = self._limits.cooldown_after_loss_streak
            self._cooldown_until = time.time() + cooldown_sec
            return False, (
                f"Consecutive loss limit ({self._consecutive_losses} losses). "
                f"Cooldown: {cooldown_sec}s"
            )

        # 4. Position concentration
        symbol_key = f"{signal.venue}:{signal.symbol}"
        existing = self._positions.get(symbol_key)
        # NOTE: exposure is calculated using avg_entry, not the current mark price.
        # For Polymarket binary markets, mark-to-market value = size * current_mid_price.
        # TODO: accept an optional `current_prices: dict[str, Decimal]` parameter in
        # check_signal so callers can supply live mid prices for accurate MTM exposure.
        current_exposure = abs(existing.size * existing.avg_entry) if existing else Decimal("0")
        new_exposure = (
            signal.size_suggestion * signal.target_price
            if signal.target_price > 0
            else signal.size_suggestion
        )
        if current_exposure + new_exposure > self._limits.max_position_per_market:
            return False, (
                f"Position limit for {symbol_key}: "
                f"{current_exposure} + {new_exposure} > {self._limits.max_position_per_market}"
            )

        # 5. Total exposure
        total_exposure = sum(
            abs(p.size * p.avg_entry) for p in self._positions.values()
        )
        if total_exposure + new_exposure > self._limits.max_total_exposure:
            return False, (
                f"Total exposure limit: "
                f"{total_exposure} + {new_exposure} > {self._limits.max_total_exposure}"
            )

        # 6. Open orders limit
        # (Would need order tracking -- simplified here)

        return True, "approved"

    def update_position(self, position: Position) -> None:
        """Update tracked position state (called after fills)."""
        key = f"{position.venue}:{position.symbol}"
        self._positions = {**self._positions, key: position}

    def update_pnl(self, realized: Decimal) -> None:
        """Record realized PnL and update equity tracking.

        IMPORTANT: ``realized`` MUST be net P&L after all fees have been deducted.
        Callers are responsible for subtracting trading fees before passing the value.
        Passing gross P&L will cause the risk manager to over-estimate equity.
        """
        self._daily_pnl = self._daily_pnl + realized
        self._current_equity = self._current_equity + realized
        if self._current_equity > self._peak_equity:
            self._peak_equity = self._current_equity
        if realized < Decimal("0"):
            self._consecutive_losses += 1
        else:
            self._consecutive_losses = 0

    def set_equity(self, equity: Decimal) -> None:
        """Set current equity level (called on startup)."""
        self._current_equity = equity
        if equity > self._peak_equity:
            self._peak_equity = equity

    def reset_daily(self) -> None:
        """Reset daily counters (call at start of each trading day).

        NOTE: ``_consecutive_losses`` is intentionally NOT reset here.
        A losing streak that spans midnight must be preserved because consecutive
        losses is a trailing measure, not a within-day one.
        """
        self._daily_pnl = Decimal("0")
        self._daily_breaches = 0

    def reset_kill_switch(self) -> None:
        """
        Manually reset the kill switch after review.
        Should only be called after a human has reviewed the situation.
        """
        self._kill_switch_active = False

    def _record_breach(self) -> None:
        """Track daily breaches; escalate to kill switch if excessive."""
        self._daily_breaches += 1
        if self._daily_breaches >= 3:
            self._kill_switch_active = True
