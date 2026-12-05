"""Lexis Report Generator: command-line interface."""

import argparse
import os
import re
import sys
from datetime import date, datetime
from decimal import Decimal, InvalidOperation

import portfolio
import report as rpt
from sample_data import SAMPLE_CSV

FORMATS = ("html", "csv", "txt")


def parse_iso_date(text):
    try:
        return datetime.strptime(text.strip(), "%Y-%m-%d").date()
    except ValueError:
        raise argparse.ArgumentTypeError(f"'{text}' is not a valid date. Use YYYY-MM-DD.")


def parse_limit(text):
    try:
        value = Decimal(text)
    except InvalidOperation:
        raise argparse.ArgumentTypeError(f"'{text}' is not a number.")
    if not value.is_finite() or not 0 < value <= 100:
        raise argparse.ArgumentTypeError("Limits must be greater than 0 and at most 100.")
    return value


def parse_currency(text):
    code = text.strip().upper()
    if not re.fullmatch(r"[A-Z]{3}", code):
        raise argparse.ArgumentTypeError("Currency must be a 3-letter code such as NGN or USD.")
    return code


def parse_formats(text):
    chosen = [f.strip().lower() for f in text.split(",") if f.strip()]
    if not chosen or any(f not in FORMATS for f in chosen):
        raise argparse.ArgumentTypeError(f"Formats must be a comma-separated list of: {', '.join(FORMATS)}.")
    return list(dict.fromkeys(chosen))


def slugify(text):
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:50] or "client"


def print_load_problems(result, limit=10):
    if not result.errors:
        return
    print(f"Skipped {len(result.errors)} invalid row(s) out of {result.rows_read}:")
    for line, message in result.errors[:limit]:
        print(f"  line {line}: {message}")
    if len(result.errors) > limit:
        print(f"  ... and {len(result.errors) - limit} more")


def cmd_sample(args):
    if os.path.exists(args.output) and not args.force:
        print(f"Error: {args.output} already exists. Use --force to overwrite it.")
        return 1
    with open(args.output, "w", encoding="utf-8", newline="") as file:
        file.write(SAMPLE_CSV)
    print(f"Sample data written to {args.output} (all names and prices are invented)")
    return 0


def cmd_validate(args):
    result = portfolio.load_holdings(args.input, args.as_of)
    print_load_problems(result)
    clients = portfolio.group_by_client(result.holdings)
    print(f"{len(result.holdings)} valid row(s) across {len(clients)} client(s); "
          f"{len(result.errors)} invalid row(s).")
    return 0 if result.holdings and not result.errors else 1


def cmd_generate(args):
    result = portfolio.load_holdings(args.input, args.as_of)
    print_load_problems(result)
    if args.strict and result.errors:
        print("Error: --strict is set and the file has invalid rows. No reports were created.")
        return 1
    if not result.holdings:
        print("Error: there are no valid holdings to report on.")
        return 1

    clients = portfolio.group_by_client(result.holdings)
    if args.client:
        wanted = args.client.strip().casefold()
        clients = [c for c in clients if c[0].casefold() == wanted]
        if not clients:
            print(f"Error: no client named '{args.client}' in the file.")
            return 1

    os.makedirs(args.out, exist_ok=True)
    reports, used = [], set()
    for name, holdings in clients:
        report = portfolio.build_report(name, holdings, args.as_of, args.max_position, args.max_class)
        reports.append(report)
        base = f"{slugify(name)}_{args.as_of.isoformat()}"
        unique, n = base, 2
        while unique in used:
            unique, n = f"{base}-{n}", n + 1
        used.add(unique)
        base_path = os.path.join(args.out, unique)
        if "html" in args.formats:
            with open(base_path + ".html", "w", encoding="utf-8") as file:
                file.write(rpt.render_html(report, args.currency, args.company))
        if "txt" in args.formats:
            with open(base_path + ".txt", "w", encoding="utf-8") as file:
                file.write(rpt.render_text(report, args.currency, args.company))
        if "csv" in args.formats:
            rpt.write_positions_csv(report, base_path + ".csv")
        print(f"{name}: value {rpt.money(report.total_value, args.currency)}, "
              f"return {rpt.fmt_pct(report.total_return_pct)}, {len(report.warnings)} alert(s) "
              f"-> {base_path}.[{', '.join(args.formats)}]")

    summary_path = os.path.join(args.out, f"summary_{args.as_of.isoformat()}.csv")
    rpt.write_summary_csv(reports, summary_path)
    print(f"\n{len(reports)} report(s) created in '{args.out}'. Summary: {summary_path}")
    return 0


def build_parser():
    parser = argparse.ArgumentParser(description="Lexis Investment automated report generator")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("sample", help="write a sample holdings CSV")
    p.add_argument("--output", default="sample_portfolio.csv")
    p.add_argument("--force", action="store_true", help="overwrite an existing file")
    p.set_defaults(func=cmd_sample)

    p = sub.add_parser("validate", help="check a holdings CSV without creating reports")
    p.add_argument("input")
    p.add_argument("--as-of", type=parse_iso_date, default=date.today())
    p.set_defaults(func=cmd_validate)

    p = sub.add_parser("generate", help="create reports from a holdings CSV")
    p.add_argument("input", help="holdings CSV file")
    p.add_argument("--out", default="reports", help="output folder (default: reports)")
    p.add_argument("--formats", type=parse_formats, default=["html", "csv", "txt"],
                   help="comma-separated: html, csv, txt (default: all)")
    p.add_argument("--client", help="only create the report for this client")
    p.add_argument("--currency", type=parse_currency, default="NGN")
    p.add_argument("--as-of", type=parse_iso_date, default=date.today(), help="report date, YYYY-MM-DD")
    p.add_argument("--company", default=rpt.COMPANY, help="name shown on the report")
    p.add_argument("--max-position", type=parse_limit, default=Decimal("25"),
                   help="alert when one position exceeds this %% of the portfolio (default 25)")
    p.add_argument("--max-class", type=parse_limit, default=Decimal("50"),
                   help="alert when one asset class exceeds this %% (default 50)")
    p.add_argument("--strict", action="store_true", help="fail if any row is invalid")
    p.set_defaults(func=cmd_generate)
    return parser


def main(argv=None):
    args = build_parser().parse_args(argv)
    try:
        return args.func(args)
    except FileNotFoundError:
        print(f"Error: file not found: {getattr(args, 'input', '')}")
    except PermissionError as error:
        print(f"Error: permission denied: {error.filename}")
    except IsADirectoryError as error:
        print(f"Error: {error.filename} is a folder, not a file.")
    except UnicodeDecodeError:
        print("Error: the file is not a readable UTF-8 text file. Save it as CSV UTF-8 and try again.")
    except ValueError as error:
        print(f"Error: {error}")
    except OSError as error:
        print(f"Error: {error}")
    return 1


if __name__ == "__main__":
    sys.exit(main())
