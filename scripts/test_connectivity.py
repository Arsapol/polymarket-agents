"""
Day 1 script: Verify connectivity to all configured venues.

Usage:
    python scripts/test_connectivity.py

Requires .env file with POLYMARKET_* credentials.
"""

from __future__ import annotations

import asyncio
import json
import os
import sys
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent))


async def test_polymarket() -> bool:
    """Test Polymarket CLOB API connectivity."""
    try:
        from py_clob_client.client import ClobClient
        from py_clob_client.clob_types import ApiCreds

        private_key = os.environ.get("POLYMARKET_PRIVATE_KEY", "")
        if not private_key:
            print("[POLYMARKET] SKIP: No private key configured")
            return False

        client = ClobClient(
            host=os.environ.get("POLYMARKET_CLOB_URL", "https://clob.polymarket.com"),
            key=private_key,
            chain_id=int(os.environ.get("POLYMARKET_CHAIN_ID", "137")),
            creds=ApiCreds(
                api_key=os.environ.get("POLYMARKET_API_KEY", ""),
                api_secret=os.environ.get("POLYMARKET_API_SECRET", ""),
                api_passphrase=os.environ.get("POLYMARKET_API_PASSPHRASE", ""),
            ),
        )

        # Test: get server time
        server_time = client.get_server_time()
        print(f"[POLYMARKET] Connected. Server time: {server_time}")

        # Test: get markets
        markets = client.get_markets()
        print(f"[POLYMARKET] Found {len(markets)} markets")

        if markets:
            market = markets[0]
            question = market.get("question", "Unknown")[:60]
            print(f"[POLYMARKET] First market: {question}")

        print("[POLYMARKET] OK")
        return True

    except ImportError:
        print("[POLYMARKET] SKIP: py-clob-client not installed (run: uv add py-clob-client)")
        return False
    except Exception as err:
        print(f"[POLYMARKET] FAIL: {err}")
        return False


async def test_binance_ws() -> bool:
    """Test Binance WebSocket connectivity (no auth needed)."""
    try:
        import websockets

        url = "wss://stream.binance.com:9443/ws/btcusdt@ticker"
        print("[BINANCE] Connecting to WebSocket...")

        async with websockets.connect(url) as ws:
            raw = await asyncio.wait_for(ws.recv(), timeout=10)
            data = json.loads(raw)
            price = data.get("c", "unknown")
            print(f"[BINANCE] BTC/USDT price: ${price}")
            print("[BINANCE] OK")
            return True

    except ImportError:
        print("[BINANCE] SKIP: websockets not installed (run: uv add websockets)")
        return False
    except asyncio.TimeoutError:
        print("[BINANCE] FAIL: WebSocket timeout (10s)")
        return False
    except Exception as err:
        print(f"[BINANCE] FAIL: {err}")
        return False


async def test_kalshi() -> bool:
    """Test Kalshi API connectivity."""
    try:
        api_key = os.environ.get("KALSHI_API_KEY", "")
        if not api_key:
            print("[KALSHI] SKIP: No API key configured")
            return False

        import aiohttp

        url = "https://trading-api.kalshi.com/trade-api/v2/exchange/status"
        headers = {"Authorization": f"Bearer {api_key}"}

        async with aiohttp.ClientSession() as session:
            async with session.get(url, headers=headers) as resp:
                if resp.status == 200:
                    data = await resp.json()
                    print(f"[KALSHI] Exchange status: {data}")
                    print("[KALSHI] OK")
                    return True
                else:
                    print(f"[KALSHI] FAIL: HTTP {resp.status}")
                    return False

    except ImportError:
        print("[KALSHI] SKIP: aiohttp not installed")
        return False
    except Exception as err:
        print(f"[KALSHI] FAIL: {err}")
        return False


async def main() -> None:
    print("=" * 60)
    print("Multi-Market Trading Bot - Connectivity Test")
    print("=" * 60)
    print()

    # Load .env if python-dotenv available
    try:
        from dotenv import load_dotenv
        load_dotenv()
    except ImportError:
        pass

    results = await asyncio.gather(
        test_polymarket(),
        test_binance_ws(),
        test_kalshi(),
    )

    print()
    print("=" * 60)
    venues = ["Polymarket", "Binance", "Kalshi"]
    for venue, ok in zip(venues, results):
        status = "PASS" if ok else "SKIP/FAIL"
        print(f"  {venue}: {status}")
    print("=" * 60)

    passed = sum(1 for r in results if r)
    print(f"\n{passed}/{len(results)} venues connected successfully.")

    if not any(results):
        print("\nNo venues connected. Check your .env file and install dependencies.")
        print("  cp .env.example .env")
        print("  uv sync")


if __name__ == "__main__":
    asyncio.run(main())
