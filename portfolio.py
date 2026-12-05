"""Lexis Report Generator: data loading, validation and portfolio calculations."""

import csv
from collections import OrderedDict
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
import re

REQUIRED_COLUMNS = ("ticker", "asset_class", "quantity", "purchase_price", "current_price")
OPTIONAL_COLUMNS = ("client", "name", "purchase_date")
ALIASES = {
    "symbol": "ticker", "asset": "asset_class", "class": "asset_class", "type": "asset_class",
    "qty": "quantity", "units": "quantity", "shares": "quantity",
    "cost_price": "purchase_price", "buy_price": "purchase_price", "cost": "purchase_price",
    "price": "current_price", "market_price": "current_price", "last_price": "current_price",
    "date": "purchase_date", "buy_date": "purchase_date", "client_name": "client",
    "security": "name", "description": "name",
}
DEFAULT_CLIENT = "Portfolio"
TICKER_RE = re.compile(r"^[A-Z0-9][A-Z0-9.\-]{0,14}$")
MAX_VALUE = Decimal("1000000000000000")  # 1e15, guards against absurd inputs
CENT = Decimal("0.01")


def q2(value):
    return value.quantize(CENT, rounding=ROUND_HALF_UP)


def pct(numerator, denominator):
    """Percentage rounded to 2 decimals, or None when the denominator is zero."""
    if denominator == 0:
        return None
    return q2(numerator / denominator * 100)


# ---------- parsing helpers ----------

def normalise_header(header):
    key = (header or "").strip().lower().replace("-", "_").replace(" ", "_")
    return ALIASES.get(key, key)


def parse_decimal(text, label, allow_zero=False):
    cleaned = (text or "").strip()
    for symbol in "₦$£€":
        cleaned = cleaned.replace(symbol, "")
    cleaned = cleaned.replace(",", "").replace(" ", "")
    if not cleaned:
        raise ValueError(f"{label} is missing")
    try:
        value = Decimal(cleaned)
    except InvalidOperation:
        raise ValueError(f"{label} '{(text or '').strip()}' is not a number")
    if not value.is_finite():
        raise ValueError(f"{label} '{(text or '').strip()}' is not a valid number")
    if value < 0 or (value == 0 and not allow_zero):
        raise ValueError(f"{label} must be {'zero or more' if allow_zero else 'greater than zero'}")
    if value > MAX_VALUE:
        raise ValueError(f"{label} is too large")
    return value


def parse_date(text, as_of):
    text = (text or "").strip()
    if not text:
        return None
    for fmt in ("%Y-%m-%d", "%d/%m/%Y"):
        try:
            parsed = datetime.strptime(text, fmt).date()
            break
        except ValueError:
            continue
    else:
        raise ValueError(f"purchase date '{text}' is not valid (use YYYY-MM-DD)")
    if parsed > as_of:
        raise ValueError(f"purchase date {parsed.isoformat()} is after the report date {as_of.isoformat()}")
    return parsed


def clean_text(value, limit=80):
    return " ".join((value or "").split())[:limit]


# ---------- loading ----------

@dataclass(frozen=True)
class Holding:
    client: str
    ticker: str
    name: str
    asset_class: str
    quantity: Decimal
    purchase_price: Decimal
    current_price: Decimal
    purchase_date: date = None


@dataclass
class LoadResult:
    holdings: list = field(default_factory=list)
    errors: list = field(default_factory=list)  # (line number, message)
    rows_read: int = 0


def load_holdings(path, as_of=None):
    """Read a CSV of holdings. Bad rows are skipped and reported, never silently ignored."""
    as_of = as_of or date.today()
    result = LoadResult()
    seen = {}
    with open(path, newline="", encoding="utf-8-sig") as file:
        reader = csv.DictReader(file)
        if not reader.fieldnames:
            raise ValueError("The file is empty or has no header row.")
        mapping = {}
        for original in reader.fieldnames:
            key = normalise_header(original)
            if key in mapping.values():
                raise ValueError(f"Duplicate column '{key}' in the header row.")
            mapping[original] = key
        missing = [c for c in REQUIRED_COLUMNS if c not in mapping.values()]
        if missing:
            raise ValueError("Missing required column(s): " + ", ".join(missing))
        reverse = {key: original for original, key in mapping.items()}

        def cell(row, key):
            original = reverse.get(key)
            return (row.get(original) or "") if original else ""

        for row in reader:
            if not any((value or "").strip() for key, value in row.items() if key is not None):
                continue  # blank line
            result.rows_read += 1
            line = reader.line_num
            try:
                ticker = cell(row, "ticker").strip().upper()
                if not TICKER_RE.match(ticker):
                    raise ValueError(f"ticker '{cell(row, 'ticker').strip()}' is not valid")
                asset_class = clean_text(cell(row, "asset_class"), 40).title()
                if not asset_class:
                    raise ValueError("asset class is missing")
                holding = Holding(
                    client=clean_text(cell(row, "client"), 60) or DEFAULT_CLIENT,
                    ticker=ticker,
                    name=clean_text(cell(row, "name")),
                    asset_class=asset_class,
                    quantity=parse_decimal(cell(row, "quantity"), "quantity"),
                    purchase_price=parse_decimal(cell(row, "purchase_price"), "purchase price"),
                    current_price=parse_decimal(cell(row, "current_price"), "current price", allow_zero=True),
                    purchase_date=parse_date(cell(row, "purchase_date"), as_of),
                )
                key = (holding.client.casefold(), holding.ticker)
                if key in seen and seen[key] != (holding.asset_class, holding.current_price):
                    raise ValueError(f"{ticker} conflicts with an earlier row (different asset class or current price)")
                seen[key] = (holding.asset_class, holding.current_price)
                result.holdings.append(holding)
            except ValueError as error:
                result.errors.append((line, str(error)))
    return result


def group_by_client(holdings):
    groups = OrderedDict()
    for holding in holdings:
        key = holding.client.casefold()
        groups.setdefault(key, (holding.client, []))[1].append(holding)
    return list(groups.values())


# ---------- calculations ----------

@dataclass
class Position:
    ticker: str
    name: str
    asset_class: str
    quantity: Decimal
    avg_cost: Decimal
    price: Decimal
    cost: Decimal
    value: Decimal
    gain: Decimal
    return_pct: object
    weight_pct: Decimal = Decimal("0")
    lots: int = 1


@dataclass
class AllocationRow:
    asset_class: str
    value: Decimal
    weight_pct: Decimal
    positions: int


@dataclass
class Report:
    client: str
    as_of: date
    positions: list
    total_cost: Decimal
    total_value: Decimal
    total_gain: Decimal
    total_return_pct: object
    allocation: list
    best: object
    worst: object
    warnings: list
    lots: int


def build_report(client, holdings, as_of, max_position=Decimal("25"), max_class=Decimal("50"),
                 loss_alert=Decimal("20")):
    if not holdings:
        raise ValueError(f"No holdings for {client}.")
    lots = OrderedDict()
    for h in holdings:
        lots.setdefault(h.ticker, []).append(h)

    positions = []
    for ticker, group in lots.items():
        quantity = sum(h.quantity for h in group)
        cost = sum(h.quantity * h.purchase_price for h in group)
        price = group[0].current_price
        value = quantity * price
        gain = value - cost
        positions.append(Position(
            ticker=ticker, name=next((h.name for h in group if h.name), ""),
            asset_class=group[0].asset_class, quantity=quantity, avg_cost=cost / quantity,
            price=price, cost=cost, value=value, gain=gain, return_pct=pct(gain, cost), lots=len(group)))

    total_cost = sum(p.cost for p in positions)
    total_value = sum(p.value for p in positions)
    total_gain = total_value - total_cost
    for p in positions:
        p.weight_pct = pct(p.value, total_value) or Decimal("0.00")
    positions.sort(key=lambda p: (-p.value, p.ticker))

    classes = OrderedDict()
    for p in positions:
        entry = classes.setdefault(p.asset_class, [Decimal("0"), 0])
        entry[0] += p.value
        entry[1] += 1
    allocation = [AllocationRow(name, value, pct(value, total_value) or Decimal("0.00"), count)
                  for name, (value, count) in classes.items()]
    allocation.sort(key=lambda a: (-a.value, a.asset_class))

    ranked = [p for p in positions if p.return_pct is not None]
    best = max(ranked, key=lambda p: (p.return_pct, p.ticker)) if ranked else None
    worst = min(ranked, key=lambda p: (p.return_pct, p.ticker)) if ranked else None

    warnings = []
    if total_value == 0:
        warnings.append("The portfolio's current market value is zero.")
    for p in positions:
        if p.weight_pct > max_position:
            warnings.append(f"{p.ticker} is {p.weight_pct}% of the portfolio (limit {max_position}%).")
    for a in allocation:
        if a.weight_pct > max_class:
            warnings.append(f"{a.asset_class} is {a.weight_pct}% of the portfolio (limit {max_class}%).")
    for p in positions:
        if p.return_pct is not None and p.return_pct <= -loss_alert:
            warnings.append(f"{p.ticker} is down {abs(p.return_pct)}% against cost.")

    return Report(client=client, as_of=as_of, positions=positions, total_cost=total_cost,
                  total_value=total_value, total_gain=total_gain,
                  total_return_pct=pct(total_gain, total_cost), allocation=allocation,
                  best=best, worst=worst, warnings=warnings, lots=len(holdings))
