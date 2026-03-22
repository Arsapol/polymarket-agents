"""Order router: routes signals to the correct venue adapter after risk checks."""

from __future__ import annotations

import structlog
from decimal import Decimal

from src.core.types import OrderRequest, OrderResult, OrderType, Signal
from src.risk.manager import RiskManager
from src.venues.base import VenueAdapter

logger = structlog.get_logger()


class OrderRouter:
    """Routes approved signals to the correct venue adapter for execution."""

    def __init__(
        self,
        adapters: dict[str, VenueAdapter],
        risk_manager: RiskManager,
    ) -> None:
        self._adapters = adapters
        self._risk = risk_manager

    async def route_signal(self, signal: Signal) -> OrderResult | None:
        """
        Process a signal: risk check -> size adjustment -> route to venue.
        Returns OrderResult on execution, None if blocked by risk.
        """
        # 1. Risk check
        approved, reason = self._risk.check_signal(signal)
        if not approved:
            logger.info(
                "signal_blocked",
                strategy=signal.strategy_name,
                venue=signal.venue,
                symbol=signal.symbol,
                reason=reason,
            )
            return None

        # 2. Build order (immutable)
        order = OrderRequest(
            venue=signal.venue,
            symbol=signal.symbol,
            side=signal.side,
            order_type=OrderType.LIMIT,
            price=signal.target_price,
            size=signal.size_suggestion,
            time_in_force="GTC",
        )

        # 3. Route to venue
        adapter = self._adapters.get(signal.venue)
        if adapter is None:
            logger.error("unknown_venue", venue=signal.venue)
            return None

        try:
            result = await adapter.place_order(order)
            logger.info(
                "order_placed",
                strategy=signal.strategy_name,
                venue=signal.venue,
                symbol=signal.symbol,
                side=signal.side.value,
                price=str(signal.target_price),
                size=str(signal.size_suggestion),
                order_id=result.order_id,
                status=result.status.value,
            )

            # 4. Update risk manager with fill info
            if result.fees > Decimal("0"):
                self._risk.update_pnl(-result.fees)

            return result

        except Exception as err:
            logger.error(
                "order_failed",
                strategy=signal.strategy_name,
                venue=signal.venue,
                symbol=signal.symbol,
                error=str(err),
            )
            raise
