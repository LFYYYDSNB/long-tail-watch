"""Rendering: Markdown brief, HTML dashboard, PNG charts.

Every data screen carries the attribution "Data by Coingecko API".
"""
import html as html_mod
import os
from datetime import datetime, timezone

ATTRIBUTION = "Data by Coingecko API"


def _fmt_usd(x):
    if x is None:
        return "n/a"
    try:
        x = float(x)
    except (TypeError, ValueError):
        return "n/a"
    if abs(x) >= 1e9:
        return f"${x / 1e9:,.2f}B"
    if abs(x) >= 1e6:
        return f"${x / 1e6:,.2f}M"
    if abs(x) >= 1:
        return f"${x:,.2f}"
    return f"${x:,.6f}"


def _fmt_pct(x):
    return f"{x:+.1f}%"


def render_markdown(report, generated_at):
    L = []
    L.append(f"# Solana Long-Tail Watch — {generated_at}")
    L.append("")
    L.append(
        "A monitoring agent for the Solana long tail: it watches trending "
        "tokens, sharp movers and new pools, checks the movers on-chain, and "
        "writes one grounded brief per run. Every number below is traceable "
        "to the data source named in **Sources**."
    )
    L.append("")
    sol = report["sol_snapshot"]
    L.append("## SOL snapshot")
    L.append("")
    L.append(
        f"- SOL: **{_fmt_usd(sol['price'])}** ({_fmt_pct(sol['change_24h'])} 24h)"
    )
    L.append("")
    L.append("## Biggest movers — Solana ecosystem (24h)")
    L.append("")
    L.append("| Token | Price | 24h | Volume 24h | Market cap | On-chain mint | Why |")
    L.append("|---|---|---|---|---|---|---|")
    for f in report["movers"]:
        mint = f.get("mint_check") or {}
        if mint.get("exists"):
            sup = mint.get("supply")
            mint_s = (
                "verified, supply "
                + (f"{sup:,.0f}" if sup is not None else "unavailable")
            )
        elif mint.get("status") == "no_mint":
            mint_s = "no Solana mint in CoinGecko record"
        elif mint.get("status") == "not_checked":
            mint_s = "not checked (not a sharp mover)"
        elif mint:
            mint_s = "not a token mint on-chain"
        else:
            mint_s = "not checked"
        L.append(
            f"| {f['name']} ({f['symbol']}) | {_fmt_usd(f['price'])} | "
            f"{_fmt_pct(f['change_24h'])} | {_fmt_usd(f['volume_24h'])} | "
            f"{_fmt_usd(f['market_cap'])} | {mint_s} | {f['why']} |"
        )
    L.append("")
    L.append("## Trending now")
    L.append("")
    for t in report["trending"]:
        flag = " **NEW**" if t["is_new"] else ""
        L.append(
            f"- {t['name']} ({t['symbol']}) — {_fmt_usd(t['price'])} "
            f"({_fmt_pct(t['change_24h'])} 24h), market-cap rank "
            f"{t['market_cap_rank'] or 'n/a'}{flag}"
        )
    L.append("")
    L.append("## Trending pools on Solana")
    L.append("")
    if report.get("pools_note"):
        L.append(f"> {report['pools_note']}")
        L.append("")
    for p in report["pools"]:
        L.append(
            f"- {p['name']} — base price "
            f"${p['base_price_usd']:.6f}, 24h {_fmt_pct(p['change_24h'])}, "
            f"24h volume {_fmt_usd(p['volume_24h_usd'])} "
            f"({p['buys_24h'] or 0} buys / {p['sells_24h'] or 0} sells)"
        )
    L.append("")
    L.append("## Category moves (24h)")
    L.append("")
    for c in report["categories"]:
        L.append(
            f"- {c['name']}: {_fmt_pct(c['change_24h'])} "
            f"(market cap {_fmt_usd(c['market_cap'])})"
        )
    L.append("")
    L.append("## Sources (every number above comes from one of these)")
    L.append("")
    for s in report["sources"]:
        L.append(f"- {s}")
    L.append("")
    L.append(f"_{ATTRIBUTION}. Generated {generated_at} UTC by the "
             f"Long-Tail Watch agent. Not financial advice._")
    return "\n".join(L) + "\n"


def render_html(report, generated_at, chart_files):
    rows = ""
    for f in report["movers"]:
        mint = f.get("mint_check") or {}
        if mint.get("exists"):
            mint_s = "verified on-chain"
        elif mint.get("status") == "no_mint":
            mint_s = "no mint in record"
        elif mint.get("status") == "not_checked":
            mint_s = "not checked"
        elif mint:
            mint_s = "not a token mint"
        else:
            mint_s = "not checked"
        cls = "up" if f["change_24h"] >= 0 else "down"
        rows += (
            f"<tr><td>{html_mod.escape(f['name'])} "
            f"({html_mod.escape(f['symbol'])})</td>"
            f"<td>{_fmt_usd(f['price'])}</td>"
            f"<td class='{cls}'>{_fmt_pct(f['change_24h'])}</td>"
            f"<td>{_fmt_usd(f['volume_24h'])}</td>"
            f"<td>{_fmt_usd(f['market_cap'])}</td>"
            f"<td>{mint_s}</td>"
            f"<td>{html_mod.escape(f['why'])}</td></tr>"
        )
    trend = "".join(
        f"<li>{html_mod.escape(t['name'])} ({html_mod.escape(t['symbol'])}) — "
        f"{_fmt_usd(t['price'])} ({_fmt_pct(t['change_24h'])} 24h)"
        f"{' <b>NEW</b>' if t['is_new'] else ''}</li>"
        for t in report["trending"]
    )
    pools = "".join(
        f"<li>{html_mod.escape(p['name'] or p['pool'])} — 24h "
        f"{_fmt_pct(p['change_24h'])}, volume {_fmt_usd(p['volume_24h_usd'])} "
        f"({p['buys_24h'] or 0} buys / {p['sells_24h'] or 0} sells)</li>"
        for p in report["pools"]
    )
    if report.get("pools_note"):
        pools += f"<p><i>{html_mod.escape(report['pools_note'])}</i></p>"
    cats = "".join(
        f"<li>{html_mod.escape(c['name'])}: {_fmt_pct(c['change_24h'])}</li>"
        for c in report["categories"]
    )
    imgs = "".join(
        f"<figure><img src='{html_mod.escape(f)}' alt='{html_mod.escape(f)}'>"
        f"<figcaption>{html_mod.escape(f)}</figcaption></figure>"
        for f in chart_files
    )
    sol = report["sol_snapshot"]
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<title>Solana Long-Tail Watch — {generated_at}</title>
<style>
body{{font-family:system-ui,sans-serif;max-width:960px;margin:2rem auto;padding:0 1rem;color:#111}}
h1{{font-size:1.6rem}} table{{border-collapse:collapse;width:100%;font-size:.9rem}}
td,th{{border:1px solid #ddd;padding:.4rem .6rem;text-align:left;vertical-align:top}}
.up{{color:#0a7a2e;font-weight:700}} .down{{color:#c00;font-weight:700}}
figure img{{max-width:100%}} .attr{{color:#555;font-size:.85rem}}
</style></head><body>
<h1>Solana Long-Tail Watch</h1>
<p>Generated {generated_at} UTC &middot; <span class="attr">{ATTRIBUTION}</span></p>
<h2>SOL snapshot</h2>
<p>SOL: <b>{_fmt_usd(sol['price'])}</b> ({_fmt_pct(sol['change_24h'])} 24h)</p>
<h2>Biggest movers — Solana ecosystem (24h)</h2>
<table><tr><th>Token</th><th>Price</th><th>24h</th><th>Volume 24h</th>
<th>Market cap</th><th>On-chain mint</th><th>Why</th></tr>{rows}</table>
<h2>Trending now</h2><ul>{trend}</ul>
<h2>Trending pools on Solana</h2><ul>{pools}</ul>
<h2>Category moves (24h)</h2><ul>{cats}</ul>
<h2>Charts</h2>{imgs}
<p class="attr">{ATTRIBUTION}. Not financial advice.</p>
</body></html>
"""


def render_charts(report, out_dir):
    """Two PNG charts with matplotlib: SOL 24h price, top movers bar chart.
    Returns the list of file names written (relative to out_dir)."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    files = []
    chart = report.get("sol_chart")
    if chart and chart.get("prices"):
        xs = [
            datetime.fromtimestamp(p[0] / 1000, tz=timezone.utc)
            for p in chart["prices"]
        ]
        ys = [p[1] for p in chart["prices"]]
        fig, ax = plt.subplots(figsize=(8, 3.2))
        ax.plot(xs, ys)
        ax.set_title("SOL price, last 24h (USD)")
        ax.tick_params(axis="x", labelrotation=25)
        fig.tight_layout()
        path = os.path.join(out_dir, "sol-24h.png")
        fig.savefig(path, dpi=120)
        plt.close(fig)
        files.append("sol-24h.png")
    movers = report["movers"]
    if movers:
        names = [f"{m['symbol']}" for m in movers]
        vals = [m["change_24h"] for m in movers]
        colors = ["#0a7a2e" if v >= 0 else "#c00" for v in vals]
        fig, ax = plt.subplots(figsize=(8, 3.2))
        ax.bar(names, vals, color=colors)
        ax.set_title("Biggest movers, Solana ecosystem — 24h % change")
        ax.axhline(0, color="#888", linewidth=0.8)
        fig.tight_layout()
        path = os.path.join(out_dir, "movers-24h.png")
        fig.savefig(path, dpi=120)
        plt.close(fig)
        files.append("movers-24h.png")
    return files
