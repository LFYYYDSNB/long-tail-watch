#!/usr/bin/env python3
"""Solana Long-Tail Watch — a market-monitoring agent (AI Agents track).

One cycle: pull live CoinGecko data for the Solana long tail, find the
sharp movers, check their mints on-chain via Solana RPC, and write one
grounded brief (Markdown + HTML dashboard + charts). Every number in the
brief is traceable to the endpoint it came from.

Usage:
    python agent.py --once            # one cycle, then exit
    python agent.py --watch 60        # repeat every 60 minutes
    python agent.py --once --out DIR  # write outputs under DIR

No API key is needed: the CoinGecko demo API is used unless
COINGECKO_API_KEY is set (Analyst plan key). The key never touches disk.
"""
import argparse
import json
import os
import sys
import time
import traceback
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from src.analyze import (
    summarize_categories,
    summarize_market,
    summarize_pools,
    summarize_trending,
    why_it_moved,
)
from src.coingecko import CoinGeckoClient, CoinGeckoError
from src.render import render_charts, render_html, render_markdown
from src.solana_rpc import SolanaClient

TOP_MOVERS = 5          # how many gainers/losers to carry into the brief
MINT_CHECKS = 3         # how many top movers get an on-chain mint check


def load_state(path):
    try:
        with open(path) as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return {"trending_ids": [], "prices": {}}


def save_state(path, state):
    with open(path, "w") as f:
        json.dump(state, f, indent=2)


def run_cycle(out_dir):
    cg = CoinGeckoClient()
    sol = SolanaClient()
    os.makedirs(out_dir, exist_ok=True)
    os.makedirs(os.path.join(out_dir, "briefs"), exist_ok=True)
    os.makedirs(os.path.join(out_dir, "dashboard"), exist_ok=True)
    state = load_state(os.path.join(out_dir, "state.json"))
    generated_at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M")

    sources = []
    # 1. SOL snapshot + market chart (for the PNG).
    px = cg.simple_price(["solana"])
    sources.append("simple/price — SOL price and 24h change")
    sol_snap = {
        "price": px["solana"]["usd"],
        "change_24h": px["solana"].get("usd_24h_change", 0.0),
    }
    chart = None
    try:
        chart = cg.market_chart("solana", days=1)
        sources.append("coins/solana/market_chart — SOL 24h price series")
    except CoinGeckoError as e:
        print(f"warning: SOL chart unavailable ({e}); continuing without it")

    # 2. Solana-ecosystem movers: two pages (top 200 by market cap),
    # sorted by 24h change.
    ranked = summarize_market(
        cg.solana_markets(100, page=1) + cg.solana_markets(100, page=2)
    )
    ranked.sort(key=lambda f: f["change_24h"], reverse=True)
    sources.append("coins/markets (category=solana-ecosystem) — movers, volume, market cap")
    movers = ranked[:TOP_MOVERS] + ranked[-TOP_MOVERS:]

    # 3. Trending + categories + pools.
    trending = summarize_trending(cg.trending(), state.get("trending_ids", []))
    sources.append("search/trending — trending coins")
    categories = summarize_categories(cg.categories())
    sources.append("coins/categories — category 24h moves")
    pools = []
    pools_note = None
    try:
        pools = summarize_pools(cg.trending_pools_solana())
        sources.append("onchain/networks/solana/trending_pools — trending Solana pools")
    except CoinGeckoError as e:
        # The onchain endpoint is gated on the demo API without a key
        # (HTTP 401). The brief continues without pools; an Analyst key
        # unlocks it.
        pools_note = (
            "Trending pools unavailable in this run: the CoinGecko demo API "
            "returned 401 for the onchain endpoint (it needs an API key). "
            "Claim the complimentary Analyst key to enable it."
        )
        print(f"warning: trending pools unavailable ({e})")

    # 4. On-chain mint checks for the sharp movers, biggest moves first
    # (MINT_CHECKS caps the extra RPC calls). States are explicit:
    # verified / not-a-mint / no mint in the CoinGecko record / not checked.
    checked = 0
    by_magnitude = sorted(
        movers, key=lambda f: abs(f["change_24h"]), reverse=True
    )
    for f in by_magnitude:
        sharp = f["is_gainer"] or f["is_loser"]
        if not sharp:
            f["mint_check"] = {"status": "not_checked"}
            continue
        if checked >= MINT_CHECKS:
            f["mint_check"] = {"status": "not_checked"}
            continue
        try:
            detail = cg.coin_detail(f["id"])
            mint = (detail.get("platforms") or {}).get("solana")
        except CoinGeckoError:
            mint = None
        if mint:
            f["mint_check"] = sol.mint_info(mint)
            checked += 1
        else:
            f["mint_check"] = {"status": "no_mint"}
    sources.append(
        "coins/{id} platforms.solana + Solana getAccountInfo/getTokenSupply "
        "— on-chain mint verification"
    )

    # 5. Reasons, grounded in the observed numbers.
    trending_ids = {t["id"] for t in trending}
    for f in movers:
        f["why"] = why_it_moved(f, f["id"] in trending_ids)

    report = {
        "sol_snapshot": sol_snap,
        "sol_chart": chart,
        "movers": movers,
        "trending": trending,
        "categories": categories,
        "pools": pools,
        "pools_note": pools_note,
        "sources": sources,
    }

    # 6. Write outputs.
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M")
    md = render_markdown(report, generated_at)
    md_path = os.path.join(out_dir, "briefs", f"brief-{stamp}.md")
    with open(md_path, "w") as f:
        f.write(md)
    dash_dir = os.path.join(out_dir, "dashboard")
    chart_files = render_charts(report, dash_dir)
    html = render_html(report, generated_at, chart_files)
    with open(os.path.join(dash_dir, "index.html"), "w") as f:
        f.write(html)
    save_state(
        os.path.join(out_dir, "state.json"),
        {"trending_ids": [t["id"] for t in trending], "prices": {}},
    )
    print(f"[{generated_at} UTC] brief written: {md_path}")
    print(f"[{generated_at} UTC] dashboard: {os.path.join(dash_dir, 'index.html')}")
    print(
        f"[{generated_at} UTC] movers: "
        + ", ".join(
            f"{m['symbol']} {m['change_24h']:+.1f}%" for m in movers
        )
    )
    return md_path


def main():
    ap = argparse.ArgumentParser(description="Solana Long-Tail Watch agent")
    ap.add_argument("--once", action="store_true", help="run one cycle and exit")
    ap.add_argument("--watch", type=int, default=0, metavar="MINUTES",
                    help="repeat every N minutes")
    ap.add_argument("--out", default="out",
                    help="output directory (default: out)")
    args = ap.parse_args()
    if args.watch > 0:
        while True:
            try:
                run_cycle(args.out)
            except Exception:
                traceback.print_exc()
            print(f"Sleeping {args.watch} min...")
            time.sleep(args.watch * 60)
    else:
        run_cycle(args.out)


if __name__ == "__main__":
    main()
