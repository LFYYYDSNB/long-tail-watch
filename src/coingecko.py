"""CoinGecko API client.

Uses the public demo API (no key required) by default. If the user claims
the complimentary Analyst plan key, set COINGECKO_API_KEY and the client
switches to the Pro host with the key header. The key is NEVER written to
disk or committed; it only ever comes from the environment.
"""
import json
import os
import time
import urllib.error
import urllib.request

DEMO_BASE = "https://api.coingecko.com/api/v3"
PRO_BASE = "https://pro-api.coingecko.com/api/v3"

# Demo API is rate-limited (roughly 5-15 calls/min). One polite pause
# between calls keeps a monitoring cycle well inside the limit.
CALL_GAP_SECONDS = 4.0


class CoinGeckoError(Exception):
    pass


class CoinGeckoClient:
    def __init__(self, api_key=None, gap=CALL_GAP_SECONDS):
        self.api_key = api_key or os.environ.get("COINGECKO_API_KEY") or None
        self.base = PRO_BASE if self.api_key else DEMO_BASE
        self.gap = gap
        self._last_call = 0.0

    def _get(self, path, params=None):
        now = time.monotonic()
        wait = self.gap - (now - self._last_call)
        if wait > 0:
            time.sleep(wait)
        url = self.base + path
        if params:
            from urllib.parse import urlencode

            url += "?" + urlencode(params)
        req = urllib.request.Request(
            url,
            headers={
                "Accept": "application/json",
                "User-Agent": "Solana-Long-Tail-Watch/1.0 (hackathon project)",
            },
        )
        if self.api_key:
            req.add_header("x-cg-pro-api-key", self.api_key)
        last_err = None
        for attempt in range(3):
            try:
                with urllib.request.urlopen(req, timeout=30) as resp:
                    self._last_call = time.monotonic()
                    return json.loads(resp.read().decode("utf-8"))
            except urllib.error.HTTPError as e:
                body = e.read().decode("utf-8", errors="ignore")[:300]
                # 429 (rate limit) and 5xx are worth one retry after a pause.
                if e.code in (429, 500, 502, 503, 504) and attempt < 2:
                    time.sleep(15 * (attempt + 1))
                    continue
                raise CoinGeckoError(f"GET {path} -> HTTP {e.code}: {body}")
            except Exception as e:  # network, timeout, bad JSON
                last_err = e
                if attempt < 2:
                    time.sleep(10 * (attempt + 1))
                    continue
                raise CoinGeckoError(f"GET {path} failed after retries: {e}")
        raise CoinGeckoError(f"GET {path} failed: {last_err}")

    # ---- endpoints used by the agent (all work on the free demo API) ----
    def ping(self):
        return self._get("/ping")

    def trending(self):
        """Trending coins (search/trending)."""
        return self._get("/search/trending")

    def solana_markets(self, per_page=100, page=1):
        """Solana-ecosystem coins, fetched by market cap and sorted
        client-side by 24h % change (the API offers no change sort)."""
        rows = self._get(
            "/coins/markets",
            {
                "vs_currency": "usd",
                "category": "solana-ecosystem",
                "order": "market_cap_desc",
                "per_page": per_page,
                "page": page,
                "price_change_percentage": "24h",
            },
        )
        rows.sort(
            key=lambda c: float(c.get("price_change_percentage_24h") or 0),
            reverse=True,
        )
        return rows

    def simple_price(self, ids):
        return self._get(
            "/simple/price",
            {
                "ids": ",".join(ids),
                "vs_currencies": "usd",
                "include_24hr_change": "true",
                "include_24hr_vol": "true",
                "include_market_cap": "true",
            },
        )

    def categories(self):
        return self._get("/coins/categories")

    def trending_pools_solana(self):
        """Top trending pools on Solana (onchain)."""
        return self._get("/onchain/networks/solana/trending_pools")

    def coin_detail(self, coin_id):
        """Full coin record; carries platforms.solana = the mint address."""
        return self._get(
            f"/coins/{coin_id}",
            {
                "localization": "false",
                "tickers": "false",
                "market_data": "false",
                "community_data": "false",
                "developer_data": "false",
                "sparkline": "false",
            },
        )

    def market_chart(self, coin_id, days=1):
        return self._get(
            f"/coins/{coin_id}/market_chart",
            {"vs_currency": "usd", "days": days},
        )
