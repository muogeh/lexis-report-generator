"""Lexis Report Generator: report formatting (HTML, text, CSV)."""

import csv
from html import escape as esc

from portfolio import q2

COMPANY = "Lexis Investment"
CURRENCY_SYMBOLS = {"NGN": "₦", "USD": "$", "GBP": "£", "EUR": "€"}
PALETTE = ["#1f4e79", "#2e86ab", "#7a9e3b", "#d98c1f", "#8e5aa8", "#c0504d", "#4f7f7f", "#7f7f7f"]
DISCLAIMER = ("This report is generated automatically from the data supplied. It is for information "
              "only and is not investment advice. Prices are as provided and have not been "
              "independently verified. Past performance does not guarantee future results.")


# ---------- formatting ----------

def money(amount, currency="NGN"):
    symbol = CURRENCY_SYMBOLS.get(currency, currency + " ")
    value = q2(amount)
    sign = "-" if value < 0 else ""
    return f"{sign}{symbol}{abs(value):,.2f}"


def fmt_pct(value, signed=True):
    if value is None:
        return "n/a"
    return f"{value:+.2f}%" if signed else f"{value:.2f}%"


def fmt_qty(value):
    return f"{value:,.4f}".rstrip("0").rstrip(".")


def tone(value):
    if value is None or value == 0:
        return "flat"
    return "pos" if value > 0 else "neg"


def safe_cell(text):
    """Stop spreadsheet programs from running text as a formula."""
    text = str(text)
    return "'" + text if text[:1] in ("=", "+", "-", "@", "\t", "\r") else text


# ---------- text report ----------

def render_text(report, currency="NGN", company=COMPANY):
    lines = [f"{company.upper()} | PORTFOLIO REPORT", "=" * 70,
             f"Client: {report.client}", f"As of:  {report.as_of.isoformat()}", "",
             f"Total cost:    {money(report.total_cost, currency)}",
             f"Market value:  {money(report.total_value, currency)}",
             f"Gain / loss:   {money(report.total_gain, currency)} ({fmt_pct(report.total_return_pct)})", "",
             "POSITIONS", "-" * 70]
    header = f"{'Ticker':<10}{'Asset class':<18}{'Value':>18}{'Return':>12}{'Weight':>10}"
    lines += [header, "-" * 70]
    for p in report.positions:
        lines.append(f"{p.ticker:<10}{p.asset_class[:16]:<18}{money(p.value, currency):>18}"
                     f"{fmt_pct(p.return_pct):>12}{fmt_pct(p.weight_pct, False):>10}")
    lines += ["", "ALLOCATION BY ASSET CLASS", "-" * 70]
    for a in report.allocation:
        lines.append(f"{a.asset_class[:30]:<32}{money(a.value, currency):>18}{fmt_pct(a.weight_pct, False):>10}")
    if report.best and report.worst:
        lines += ["", f"Best performer:  {report.best.ticker} ({fmt_pct(report.best.return_pct)})",
                  f"Weakest:         {report.worst.ticker} ({fmt_pct(report.worst.return_pct)})"]
    lines += ["", "ALERTS", "-" * 70]
    lines += [f"* {w}" for w in report.warnings] or ["None"]
    lines += ["", DISCLAIMER]
    return "\n".join(lines) + "\n"


# ---------- CSV ----------

def write_positions_csv(report, path):
    with open(path, "w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)
        writer.writerow(["Ticker", "Name", "Asset Class", "Quantity", "Average Cost", "Current Price",
                         "Cost", "Market Value", "Gain/Loss", "Return %", "Weight %"])
        for p in report.positions:
            writer.writerow([safe_cell(p.ticker), safe_cell(p.name), safe_cell(p.asset_class),
                             fmt_qty(p.quantity), q2(p.avg_cost), q2(p.price), q2(p.cost), q2(p.value),
                             q2(p.gain), "" if p.return_pct is None else p.return_pct, p.weight_pct])


def write_summary_csv(reports, path):
    with open(path, "w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)
        writer.writerow(["Client", "Positions", "Total Cost", "Market Value", "Gain/Loss", "Return %", "Alerts"])
        for r in reports:
            writer.writerow([safe_cell(r.client), len(r.positions), q2(r.total_cost), q2(r.total_value),
                             q2(r.total_gain), "" if r.total_return_pct is None else r.total_return_pct,
                             len(r.warnings)])


# ---------- HTML ----------

CSS = """
:root{--ink:#1c2733;--muted:#5d6b7a;--line:#d9e0e7;--brand:#1f4e79;--pos:#1b7f3b;--neg:#b3261e;--bg:#f4f6f8;--card:#fff}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);font-family:"Segoe UI",Helvetica,Arial,sans-serif;font-size:14px;line-height:1.5}
.page{max-width:980px;margin:24px auto;background:var(--card);padding:36px 40px;border:1px solid var(--line)}
header{display:flex;justify-content:space-between;align-items:flex-end;border-bottom:3px solid var(--brand);padding-bottom:14px;margin-bottom:22px}
.brand{font-size:13px;letter-spacing:.14em;text-transform:uppercase;color:var(--brand);font-weight:700}
h1{margin:4px 0 0;font-size:24px}
.meta{text-align:right;color:var(--muted);font-size:13px}
h2{font-size:16px;margin:28px 0 10px;color:var(--brand);border-bottom:1px solid var(--line);padding-bottom:6px}
.kpis{display:grid;grid-template-columns:repeat(4,1fr);gap:12px}
.kpi{border:1px solid var(--line);border-radius:6px;padding:12px 14px}
.kpi .label{color:var(--muted);font-size:12px;text-transform:uppercase;letter-spacing:.05em}
.kpi .value{font-size:19px;font-weight:700;margin-top:4px;word-break:break-word}
.pos{color:var(--pos)}.neg{color:var(--neg)}.flat{color:var(--ink)}
.table-wrap{overflow-x:auto}
table{width:100%;border-collapse:collapse;font-size:13px}
th,td{padding:8px 8px;border-bottom:1px solid var(--line);text-align:right;white-space:nowrap}
th{background:#eef2f6;color:#33414f;font-size:12px}
th:first-child,td:first-child{text-align:left}
td .sub{display:block;color:var(--muted);font-size:11px;white-space:normal}
tfoot td{font-weight:700;border-top:2px solid var(--brand);border-bottom:none}
.two{display:grid;grid-template-columns:1fr 1fr;gap:12px}
.card{border:1px solid var(--line);border-radius:6px;padding:12px 14px}
.card .label{color:var(--muted);font-size:12px;text-transform:uppercase;letter-spacing:.05em}
.alerts{margin:0;padding-left:18px}
.alerts li{margin:4px 0}
.ok{color:var(--muted)}
svg{width:100%;height:auto;display:block}
svg .lbl,svg .val{font-size:12px;fill:#1c2733;font-family:"Segoe UI",Helvetica,Arial,sans-serif}
.disclaimer{margin-top:28px;padding-top:12px;border-top:1px solid var(--line);color:var(--muted);font-size:11.5px}
@media (max-width:720px){.page{padding:20px 16px;margin:0}.kpis{grid-template-columns:1fr 1fr}.two{grid-template-columns:1fr}header{flex-direction:column;align-items:flex-start}.meta{text-align:left;margin-top:8px}}
@media print{body{background:#fff;-webkit-print-color-adjust:exact;print-color-adjust:exact}.page{border:none;margin:0;padding:0;max-width:none}tr,.kpi,.card{break-inside:avoid}@page{size:A4;margin:14mm}}
"""


def allocation_svg(allocation):
    row_h, width, label_w = 30, 640, 170
    bar_max = width - label_w - 70
    height = row_h * len(allocation) + 6
    parts = [f'<svg viewBox="0 0 {width} {height}" role="img" aria-label="Allocation by asset class">']
    for i, a in enumerate(allocation):
        y = i * row_h + 4
        bar = max(float(a.weight_pct) / 100 * bar_max, 1.5)
        parts.append(f'<text class="lbl" x="0" y="{y + 15}">{esc(a.asset_class[:26])}</text>')
        parts.append(f'<rect x="{label_w}" y="{y}" width="{bar:.1f}" height="20" rx="3" '
                     f'fill="{PALETTE[i % len(PALETTE)]}"/>')
        parts.append(f'<text class="val" x="{label_w + bar + 8:.1f}" y="{y + 15}">{a.weight_pct:.1f}%</text>')
    parts.append("</svg>")
    return "".join(parts)


def render_html(report, currency="NGN", company=COMPANY):
    m = lambda amount: esc(money(amount, currency))
    rows = []
    for p in report.positions:
        name = f'<span class="sub">{esc(p.name)}</span>' if p.name else ""
        rows.append(
            f"<tr><td><strong>{esc(p.ticker)}</strong>{name}</td><td>{esc(p.asset_class)}</td>"
            f"<td>{esc(fmt_qty(p.quantity))}</td><td>{m(p.avg_cost)}</td><td>{m(p.price)}</td>"
            f"<td>{m(p.cost)}</td><td>{m(p.value)}</td>"
            f'<td class="{tone(p.gain)}">{m(p.gain)}</td>'
            f'<td class="{tone(p.return_pct)}">{esc(fmt_pct(p.return_pct))}</td>'
            f"<td>{esc(fmt_pct(p.weight_pct, False))}</td></tr>")
    footer = (f"<tr><td>Total</td><td></td><td></td><td></td><td></td><td>{m(report.total_cost)}</td>"
              f"<td>{m(report.total_value)}</td><td class=\"{tone(report.total_gain)}\">{m(report.total_gain)}</td>"
              f"<td class=\"{tone(report.total_return_pct)}\">{esc(fmt_pct(report.total_return_pct))}</td>"
              f"<td>{'100.0%' if report.total_value else 'n/a'}</td></tr>")

    highlights = ""
    if report.best and report.worst:
        def card(label, p):
            return (f'<div class="card"><div class="label">{label}</div><div><strong>{esc(p.ticker)}</strong> '
                    f'<span class="{tone(p.return_pct)}">{esc(fmt_pct(p.return_pct))}</span></div>'
                    f'<div class="ok">{esc(p.name or p.asset_class)}</div></div>')
        highlights = ('<h2>Highlights</h2><div class="two">' + card("Best performer", report.best)
                      + card("Weakest performer", report.worst) + "</div>")

    alerts = ("<ul class=\"alerts\">" + "".join(f"<li>{esc(w)}</li>" for w in report.warnings) + "</ul>"
              if report.warnings else '<p class="ok">No alerts. All positions are within the set limits.</p>')

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(report.client)} | Portfolio Report | {esc(company)}</title>
<style>{CSS}</style>
</head>
<body>
<div class="page">
<header>
<div><div class="brand">{esc(company)}</div><h1>Portfolio Report</h1></div>
<div class="meta"><strong>{esc(report.client)}</strong><br>As of {esc(report.as_of.isoformat())}<br>Currency: {esc(currency)}</div>
</header>

<div class="kpis">
<div class="kpi"><div class="label">Market value</div><div class="value">{m(report.total_value)}</div></div>
<div class="kpi"><div class="label">Total cost</div><div class="value">{m(report.total_cost)}</div></div>
<div class="kpi"><div class="label">Gain / loss</div><div class="value {tone(report.total_gain)}">{m(report.total_gain)}</div></div>
<div class="kpi"><div class="label">Total return</div><div class="value {tone(report.total_return_pct)}">{esc(fmt_pct(report.total_return_pct))}</div></div>
</div>

<h2>Allocation by asset class</h2>
{allocation_svg(report.allocation)}

<h2>Positions ({len(report.positions)})</h2>
<div class="table-wrap">
<table>
<thead><tr><th>Holding</th><th>Asset class</th><th>Quantity</th><th>Avg cost</th><th>Price</th><th>Cost</th><th>Value</th><th>Gain / loss</th><th>Return</th><th>Weight</th></tr></thead>
<tbody>
{"".join(rows)}
</tbody>
<tfoot>{footer}</tfoot>
</table>
</div>

{highlights}

<h2>Alerts</h2>
{alerts}

<p class="disclaimer">{esc(DISCLAIMER)}<br>Prepared by {esc(company)}. Generated on the report date shown above.</p>
</div>
</body>
</html>
"""
