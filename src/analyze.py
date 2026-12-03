"""Analysis: turn raw CoinGecko data into grounded findings.

Every finding carries the numbers it rests on and where they came from.
The agent never invents a reason; each "why" note is a rule applied to
observed data (price move + volume + trending status + category move).
"""

GAINER_THRESHOLD_PCT = 15.0   # 24h rise that counts as "sharp"
LOSER_THRESHOLD_PCT = -15.0   # 24h fall that counts as "sharp"
VOLUME_SPIKE_RATIO = 0.20     # 24h volume > 20% of market cap = heavy flow


def _pct(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return 0.0


def summarize_market(coins):
    """coins: /coins/markets rows. Returns per-coin finding dicts."""
    out = []
    for c in coins:
        change = _pct(c.get("price_change_percentage_24h"))
        price = _pct(c.get("current_price"))
        vol = _pct(c.get("total_volume"))
        mcap = _pct(c.get("market_cap"))
        vol_ratio = (vol / mcap) if mcap > 0 else 0.0
        out.append(
            {
                "id": c.get("id"),
                "symbol": (c.get("symbol") or "").upper(),
                "name": c.get("name"),
                "price": price,
                "change_24h": change,
                "volume_24h": vol,
                "market_cap": mcap,
                "volume_ratio": vol_ratio,
                "is_gainer": change >= GAINER_THRESHOLD_PCT,
                "is_loser": change <= LOSER_THRESHOLD_PCT,
                "volume_spike": vol_ratio >= VOLUME_SPIKE_RATIO,
            }
        )
    return out


def why_it_moved(f, is_trending):
    """Rule-based explanation, each clause tied to an observed number.
    Category moves are NOT cited per coin: the categories endpoint does
    not map coins to categories, so citing them would be fabrication."""
    parts = []
    ch = f["change_24h"]
    if ch >= GAINER_THRESHOLD_PCT:
        parts.append(f"up {ch:.1f}% in 24h")
    elif ch <= LOSER_THRESHOLD_PCT:
        parts.append(f"down {abs(ch):.1f}% in 24h")
    else:
        parts.append(f"{ch:+.1f}% in 24h")
    if f["volume_spike"]:
        parts.append(
            f"heavy flow: 24h volume ${f['volume_24h']:,.0f} is "
            f"{f['volume_ratio'] * 100:.0f}% of its market cap"
        )
    else:
        parts.append(
            f"thin flow: 24h volume is only "
            f"{f['volume_ratio'] * 100:.1f}% of its market cap"
        )
    if is_trending:
        parts.append("also in CoinGecko trending search right now")
    if f["is_gainer"] and f["volume_spike"]:
        parts.append("verdict: volume-backed move, not just a thin-market print")
    elif f["is_gainer"]:
        parts.append("verdict: sharp rise on thin volume — treat as fragile")
    elif f["is_loser"] and f["volume_spike"]:
        parts.append("verdict: heavy selling, not a quiet drift")
    elif f["is_loser"]:
        parts.append("verdict: sliding on light volume")
    return "; ".join(parts) + "."


def summarize_categories(categories, top_n=5, min_market_cap=10_000_000):
    """Biggest 24h category moves. Tiny categories are excluded: their
    24h changes are denominator noise (e.g. +800% on a $9k market cap)."""
    rows = []
    for c in categories:
        mcap = _pct(c.get("market_cap"))
        if mcap < min_market_cap:
            continue
        rows.append(
            {
                "id": c.get("id"),
                "name": c.get("name"),
                "change_24h": _pct(c.get("market_cap_change_24h")),
                "market_cap": mcap,
            }
        )
    rows.sort(key=lambda r: abs(r["change_24h"]), reverse=True)
    return rows[:top_n]


def summarize_trending(trending, previous_ids):
    """Trending coins, flagging which are new since the previous run."""
    items = []
    for entry in trending.get("coins", []):
        item = entry.get("item", {})
        cid = item.get("id")
        data = item.get("data", {}) or {}
        items.append(
            {
                "id": cid,
                "name": item.get("name"),
                "symbol": (item.get("symbol") or "").upper(),
                "market_cap_rank": item.get("market_cap_rank"),
                "price": _pct(data.get("price")),
                "change_24h": _pct(
                    (data.get("price_change_percentage_24h") or {}).get("usd")
                ),
                "is_new": cid not in previous_ids,
            }
        )
    return items


def summarize_pools(pools, top_n=5):
    """Trending Solana pools: token pair, price, 24h volume and 24h move."""
    rows = []
    for p in (pools.get("data") or [])[:top_n]:
        attr = p.get("attributes", {}) or {}
        vol = attr.get("volume_usd") or {}
        chg = attr.get("price_change_percentage") or {}
        tx = attr.get("transactions") or {}
        h24 = tx.get("h24") or {}
        rows.append(
            {
                "pool": p.get("id"),
                "name": attr.get("name"),
                "base_price_usd": _pct(attr.get("base_token_price_usd")),
                "volume_24h_usd": _pct(vol.get("h24")),
                "change_24h": _pct(chg.get("h24")),
                "buys_24h": h24.get("buys"),
                "sells_24h": h24.get("sells"),
            }
        )
    return rows
