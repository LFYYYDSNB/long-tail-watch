# Solana Long-Tail Watch

A market-monitoring agent for the Solana long tail — an entry for the
**Long Tail: a CoinGecko API Hackathon on Solana** (AI Agents track).

Every run, the agent pulls live CoinGecko data for the Solana ecosystem,
finds the sharp movers, checks their mints on-chain, and writes one
grounded brief: a Markdown report, an HTML dashboard and two charts.
Every number in the brief is traceable to the data source named in its
**Sources** section. The agent never invents a reason — each "why" note is
a rule applied to observed numbers (price move + volume + trending status).

![SOL 24h price](screenshots/sol-24h.png)
![Biggest movers, 24h % change](screenshots/movers-24h.png)

*Sample output from a live run on 2 Dec 2026 — see
[sample-brief.md](sample-brief.md) for the full brief. Data by Coingecko API.*

## What it watches

- **SOL snapshot** — price and 24h change.
- **Biggest movers** in the Solana ecosystem (top 200 coins by market cap,
  sorted by 24h % change): price, volume, market cap, and an on-chain mint
  check for the sharpest movers.
- **Trending now** — CoinGecko trending search, flagged **NEW** when a coin
  was not trending on the previous run.
- **Trending pools on Solana** — pool, base price, 24h move, 24h volume,
  buys/sells.
- **Category moves** — biggest 24h category moves (tiny categories under
  $10M market cap are excluded: their % moves are denominator noise).

## How to run

```bash
pip install -r requirements.txt   # only matplotlib, for the PNG charts
python agent.py --once            # one monitoring cycle, then exit
python agent.py --watch 60        # repeat every 60 minutes
python agent.py --once --out DIR  # write outputs under DIR
```

Outputs go to `out/` (override with `--out`):

- `out/briefs/brief-YYYYMMDD-HHMM.md` — the brief for that run
- `out/dashboard/index.html` — the HTML dashboard for the latest run
- `out/dashboard/*.png` — the charts
- `out/state.json` — what was trending last run (so the next run can
  flag what is NEW)

## How CoinGecko API is used

All market data comes from the CoinGecko API (demo API, no key needed):

| Data | Endpoint |
|---|---|
| SOL price + 24h change | `simple/price` |
| SOL 24h price series (chart) | `coins/solana/market_chart` |
| Solana-ecosystem movers, volume, market cap | `coins/markets` (category=solana-ecosystem) |
| Trending coins | `search/trending` |
| Category 24h moves | `coins/categories` |
| Trending Solana pools | `onchain/networks/solana/trending_pools` |
| Token mint address for on-chain checks | `coins/{id}` (`platforms.solana`) |

The demo API is rate-limited, so the client pauses between calls and
retries transient failures. If you claim the complimentary Analyst plan
key (access form, by 12 Dec), set `COINGECKO_API_KEY` and the client
switches to the Pro host — the onchain pools endpoint, which the demo API
sometimes refuses with 401, works with a key. The key is read only from
the environment and is never written to disk or committed.

Every screen that shows CoinGecko data carries the attribution
**"Data by Coingecko API"** (in the brief footer and on the dashboard).

## How Solana is used

- **On-chain mint verification:** for the sharpest movers, the agent takes
  the mint address from CoinGecko and checks it against Solana mainnet
  via public JSON-RPC (`getAccountInfo` with `jsonParsed`, then
  `getTokenSupply`): does the mint account exist, what are its decimals
  and supply, who holds mint/freeze authority. The brief shows
  "verified, supply …" only when the chain confirms it.
- **On-chain pools:** trending pools come from CoinGecko's onchain data
  for the Solana network (`onchain/networks/solana/trending_pools`).
- The RPC endpoint is configurable with `SOLANA_RPC_URL`
  (default: the public `https://api.mainnet-beta.solana.com`).

## Notes and limits

- The agent only reads data. It never trades, never moves funds, never
  signs anything, and holds no keys.
- The onchain pools endpoint is flaky on the demo API (it sometimes
  returns 401 without a key); the agent logs a warning and continues
  without pools instead of failing the run.
- The demo API has no sorting by 24h % change, so the agent fetches the
  top 200 Solana-ecosystem coins by market cap and sorts them itself.
  Very small coins outside the top 200 can be missed as movers — the
  trending section still catches the explosive ones.
- Briefs are not financial advice.
