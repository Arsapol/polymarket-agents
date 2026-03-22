"""SQLite state store for MVP. Tracks trades, positions, and bot state.

Migrate to PostgreSQL + TimescaleDB when scaling (month 2-3).
"""

from __future__ import annotations

import aiosqlite
from decimal import Decimal
from pathlib import Path

from src.core.types import NormalizedTick, OrderResult, Position

SCHEMA = """
CREATE TABLE IF NOT EXISTS trades (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    order_id TEXT NOT NULL,
    venue TEXT NOT NULL,
    symbol TEXT NOT NULL,
    side TEXT NOT NULL,
    price REAL NOT NULL,
    size REAL NOT NULL,
    fees REAL NOT NULL,
    strategy TEXT NOT NULL,
    signal_confidence REAL,
    timestamp_ms INTEGER NOT NULL,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS positions (
    venue TEXT NOT NULL,
    symbol TEXT NOT NULL,
    size REAL NOT NULL DEFAULT 0,
    avg_entry REAL NOT NULL DEFAULT 0,
    realized_pnl REAL NOT NULL DEFAULT 0,
    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (venue, symbol)
);

CREATE TABLE IF NOT EXISTS ticks (
    venue TEXT NOT NULL,
    symbol TEXT NOT NULL,
    bid REAL NOT NULL,
    ask REAL NOT NULL,
    bid_size REAL,
    ask_size REAL,
    timestamp_ms INTEGER NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_ticks_symbol_ts ON ticks(venue, symbol, timestamp_ms);

CREATE TABLE IF NOT EXISTS strategy_metrics (
    strategy TEXT NOT NULL,
    date TEXT NOT NULL,
    trades INTEGER DEFAULT 0,
    wins INTEGER DEFAULT 0,
    losses INTEGER DEFAULT 0,
    gross_pnl REAL DEFAULT 0,
    fees_paid REAL DEFAULT 0,
    net_pnl REAL DEFAULT 0,
    max_drawdown REAL DEFAULT 0,
    PRIMARY KEY (strategy, date)
);

CREATE TABLE IF NOT EXISTS bot_state (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL,
    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
);
"""


class DataStore:
    """Async SQLite data store for trades, positions, ticks, and bot state."""

    def __init__(self, db_path: str = "data/bot.db") -> None:
        self._db_path = db_path
        self._db: aiosqlite.Connection | None = None

    async def initialize(self) -> None:
        """Create database and tables."""
        Path(self._db_path).parent.mkdir(parents=True, exist_ok=True)
        self._db = await aiosqlite.connect(self._db_path)
        await self._db.executescript(SCHEMA)
        await self._db.commit()

    async def close(self) -> None:
        if self._db:
            await self._db.close()

    async def record_trade(
        self,
        result: OrderResult,
        strategy: str,
        side: str,
        confidence: float | None = None,
    ) -> None:
        """Record a completed trade."""
        if not self._db:
            raise RuntimeError("DataStore not initialized")
        await self._db.execute(
            """INSERT INTO trades (order_id, venue, symbol, side, price, size, fees,
               strategy, signal_confidence, timestamp_ms)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                result.order_id,
                result.venue,
                "",  # symbol from order context
                side,
                float(result.avg_fill_price),
                float(result.filled_size),
                float(result.fees),
                strategy,
                confidence,
                result.timestamp_ms,
            ),
        )
        await self._db.commit()

    async def record_tick(self, tick: NormalizedTick) -> None:
        """Record a tick for backtesting data collection."""
        if not self._db:
            raise RuntimeError("DataStore not initialized")
        await self._db.execute(
            "INSERT INTO ticks (venue, symbol, bid, ask, bid_size, ask_size, timestamp_ms) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (
                tick.venue,
                tick.symbol,
                float(tick.bid),
                float(tick.ask),
                float(tick.bid_size),
                float(tick.ask_size),
                tick.timestamp_ms,
            ),
        )
        await self._db.commit()

    async def get_positions(self) -> list[Position]:
        """Load all positions from database."""
        if not self._db:
            raise RuntimeError("DataStore not initialized")
        cursor = await self._db.execute("SELECT venue, symbol, size, avg_entry, realized_pnl FROM positions")
        rows = await cursor.fetchall()
        return [
            Position(
                venue=row[0],
                symbol=row[1],
                size=Decimal(str(row[2])),
                avg_entry=Decimal(str(row[3])),
                unrealized_pnl=Decimal("0"),
                realized_pnl=Decimal(str(row[4])),
            )
            for row in rows
        ]

    async def save_state(self, key: str, value: str) -> None:
        """Save bot state for crash recovery."""
        if not self._db:
            raise RuntimeError("DataStore not initialized")
        await self._db.execute(
            "INSERT OR REPLACE INTO bot_state (key, value, updated_at) VALUES (?, ?, CURRENT_TIMESTAMP)",
            (key, value),
        )
        await self._db.commit()

    async def load_state(self, key: str) -> str | None:
        """Load bot state after restart."""
        if not self._db:
            raise RuntimeError("DataStore not initialized")
        cursor = await self._db.execute("SELECT value FROM bot_state WHERE key = ?", (key,))
        row = await cursor.fetchone()
        return row[0] if row else None
