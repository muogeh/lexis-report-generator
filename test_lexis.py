import csv
import os
import tempfile
import unittest
from datetime import date
from decimal import Decimal

import portfolio
import report as rpt
import main as cli
from sample_data import SAMPLE_CSV

AS_OF = date(2026, 12, 5)
HEADER = "client,ticker,name,asset_class,quantity,purchase_price,current_price,purchase_date\n"


def write_csv(text, name="data.csv"):
    path = os.path.join(tempfile.mkdtemp(), name)
    with open(path, "w", encoding="utf-8", newline="") as file:
        file.write(text)
    return path


def load(rows, header=HEADER):
    return portfolio.load_holdings(write_csv(header + rows), AS_OF)


class ParsingTests(unittest.TestCase):
    def test_valid_row_loads(self):
        result = load("Ada,abc,Alpha Ltd,equities,100,10,12,2025-01-01\n")
        self.assertEqual(result.errors, [])
        h = result.holdings[0]
        self.assertEqual((h.ticker, h.asset_class, h.quantity), ("ABC", "Equities", Decimal("100")))

    def test_numbers_with_commas_and_symbols(self):
        h = load("Ada,ABC,Alpha,Equities,\"1,000\",₦10.50,\"₦1,200.25\",\n").holdings[0]
        self.assertEqual((h.quantity, h.purchase_price, h.current_price),
                         (Decimal("1000"), Decimal("10.50"), Decimal("1200.25")))

    def test_bad_numbers_rejected(self):
        for bad in ["abc", "", "-5", "0", "nan", "inf", "1e999999"]:
            result = load(f"Ada,ABC,Alpha,Equities,{bad},10,12,\n")
            self.assertEqual(len(result.errors), 1, bad)
            self.assertEqual(result.holdings, [], bad)

    def test_zero_current_price_allowed_but_not_zero_purchase_price(self):
        self.assertEqual(len(load("Ada,ABC,A,Equities,1,10,0,\n").holdings), 1)
        self.assertEqual(len(load("Ada,ABC,A,Equities,1,0,10,\n").errors), 1)

    def test_bad_ticker_and_missing_asset_class(self):
        self.assertEqual(len(load("Ada,,A,Equities,1,10,12,\n").errors), 1)
        self.assertEqual(len(load("Ada,AB C!,A,Equities,1,10,12,\n").errors), 1)
        self.assertEqual(len(load("Ada,ABC,A,,1,10,12,\n").errors), 1)

    def test_dates(self):
        self.assertEqual(load("Ada,ABC,A,Equities,1,10,12,15/03/2025\n").holdings[0].purchase_date, date(2025, 3, 15))
        self.assertEqual(len(load("Ada,ABC,A,Equities,1,10,12,2027-01-01\n").errors), 1)
        self.assertEqual(len(load("Ada,ABC,A,Equities,1,10,12,not-a-date\n").errors), 1)

    def test_good_rows_survive_bad_rows(self):
        result = load("Ada,ABC,A,Equities,1,10,12,\nAda,BAD,B,Equities,x,10,12,\nAda,XYZ,C,Cash,1,5,5,\n")
        self.assertEqual((len(result.holdings), len(result.errors), result.rows_read), (2, 1, 3))
        self.assertEqual(result.errors[0][0], 3)  # the line number in the file

    def test_blank_lines_ignored(self):
        self.assertEqual(load("\nAda,ABC,A,Equities,1,10,12,\n\n,,,,,,,\n").rows_read, 1)

    def test_missing_required_column(self):
        with self.assertRaises(ValueError):
            portfolio.load_holdings(write_csv("client,ticker,quantity\nAda,ABC,1\n"), AS_OF)

    def test_empty_file_and_duplicate_columns(self):
        with self.assertRaises(ValueError):
            portfolio.load_holdings(write_csv(""), AS_OF)
        with self.assertRaises(ValueError):
            portfolio.load_holdings(write_csv("ticker,symbol,asset_class,quantity,purchase_price,current_price\n"), AS_OF)

    def test_header_aliases_and_bom(self):
        text = "\ufeffSymbol,Asset Class,Qty,Cost Price,Market Price\nabc,Equities,2,10,15\n"
        h = portfolio.load_holdings(write_csv(text), AS_OF).holdings[0]
        self.assertEqual((h.ticker, h.client, h.current_price), ("ABC", "Portfolio", Decimal("15")))

    def test_conflicting_prices_for_same_ticker_rejected(self):
        result = load("Ada,ABC,A,Equities,1,10,12,\nAda,ABC,A,Equities,1,11,13,\n")
        self.assertEqual((len(result.holdings), len(result.errors)), (1, 1))

    def test_missing_file_and_bad_encoding(self):
        with self.assertRaises(FileNotFoundError):
            portfolio.load_holdings("/no/such/file.csv", AS_OF)
        path = os.path.join(tempfile.mkdtemp(), "bad.csv")
        with open(path, "wb") as file:
            file.write(b"ticker,asset_class\n\xff\xfe\x00bad\n")
        with self.assertRaises(UnicodeDecodeError):
            portfolio.load_holdings(path, AS_OF)

    def test_clients_grouped_case_insensitively(self):
        groups = portfolio.group_by_client(load(
            "Ada,ABC,A,Equities,1,10,12,\nada,XYZ,B,Cash,1,5,5,\nBen,ABC,A,Equities,1,10,12,\n").holdings)
        self.assertEqual([(name, len(h)) for name, h in groups], [("Ada", 2), ("Ben", 1)])


class CalculationTests(unittest.TestCase):
    def build(self, rows, **kwargs):
        holdings = load(rows).holdings
        return portfolio.build_report("Ada", holdings, AS_OF, **kwargs)

    def test_basic_totals(self):
        r = self.build("Ada,ABC,A,Equities,100,10,15,\nAda,XYZ,B,Cash,50,20,20,\n")
        self.assertEqual((r.total_cost, r.total_value, r.total_gain), (Decimal("2000"), Decimal("2500"), Decimal("500")))
        self.assertEqual(r.total_return_pct, Decimal("25.00"))

    def test_lots_are_combined_by_ticker(self):
        r = self.build("Ada,ABC,A,Equities,100,10,15,\nAda,ABC,A,Equities,100,20,15,\n")
        self.assertEqual(len(r.positions), 1)
        p = r.positions[0]
        self.assertEqual((p.quantity, p.avg_cost, p.cost, p.value, p.lots),
                         (Decimal("200"), Decimal("15"), Decimal("3000"), Decimal("3000"), 2))
        self.assertEqual(p.return_pct, Decimal("0.00"))

    def test_weights_and_allocation(self):
        r = self.build("Ada,ABC,A,Equities,100,10,10,\nAda,XYZ,B,Cash,100,30,30,\n")
        self.assertEqual([p.weight_pct for p in r.positions], [Decimal("75.00"), Decimal("25.00")])
        self.assertEqual([(a.asset_class, a.weight_pct) for a in r.allocation],
                         [("Cash", Decimal("75.00")), ("Equities", Decimal("25.00"))])

    def test_loss_and_best_worst(self):
        r = self.build("Ada,WIN,A,Equities,10,10,20,\nAda,LOSE,B,Equities,10,10,5,\n")
        self.assertEqual((r.best.ticker, r.worst.ticker), ("WIN", "LOSE"))
        self.assertEqual(r.worst.return_pct, Decimal("-50.00"))
        self.assertEqual(r.total_gain, Decimal("50"))

    def test_zero_value_portfolio_does_not_crash(self):
        r = self.build("Ada,DEAD,A,Equities,10,10,0,\n")
        self.assertEqual(r.total_value, 0)
        self.assertEqual(r.positions[0].weight_pct, Decimal("0.00"))
        self.assertTrue(any("zero" in w for w in r.warnings))
        rpt.render_html(r), rpt.render_text(r)

    def test_alert_thresholds(self):
        r = self.build("Ada,BIG,A,Equities,90,10,10,\nAda,SML,B,Fixed Income,10,10,10,\n")
        text = " ".join(r.warnings)
        self.assertIn("BIG is 90.00%", text)
        self.assertIn("Equities is 90.00%", text)
        self.assertNotIn("SML", text)
        quiet = self.build("Ada,BIG,A,Equities,90,10,10,\nAda,SML,B,Cash,10,10,10,\n",
                           max_position=Decimal("95"), max_class=Decimal("95"))
        self.assertEqual(quiet.warnings, [])

    def test_deep_loss_alert(self):
        r = self.build("Ada,AAA,A,Equities,50,10,10,\nAda,BBB,B,Cash,50,10,5,\n", max_position=Decimal("100"),
                       max_class=Decimal("100"))
        self.assertTrue(any("BBB is down 50.00%" in w for w in r.warnings))

    def test_no_holdings_rejected(self):
        with self.assertRaises(ValueError):
            portfolio.build_report("Ada", [], AS_OF)

    def test_decimal_precision_no_float_drift(self):
        r = self.build("Ada,AAA,A,Equities,3,0.10,0.10,\nAda,BBB,B,Cash,3,0.20,0.20,\n")
        self.assertEqual(r.total_value, Decimal("0.90"))

    def test_fractional_quantity(self):
        r = self.build("Ada,AAA,A,Equities,0.5,100,120,\n")
        self.assertEqual(r.total_value, Decimal("60.0"))


class FormattingTests(unittest.TestCase):
    def test_money(self):
        self.assertEqual(rpt.money(Decimal("1234567.891")), "₦1,234,567.89")
        self.assertEqual(rpt.money(Decimal("-50"), "USD"), "-$50.00")
        self.assertEqual(rpt.money(Decimal("5"), "CHF"), "CHF 5.00")

    def test_pct_and_quantity(self):
        self.assertEqual(rpt.fmt_pct(Decimal("12.5")), "+12.50%")
        self.assertEqual(rpt.fmt_pct(None), "n/a")
        self.assertEqual(rpt.fmt_qty(Decimal("1000")), "1,000")
        self.assertEqual(rpt.fmt_qty(Decimal("0.5000")), "0.5")

    def test_zero_cost_return_is_none(self):
        self.assertIsNone(portfolio.pct(Decimal("5"), Decimal("0")))

    def test_html_escapes_untrusted_text(self):
        rows = "<script>alert(1)</script>,ABC,<b>Bold</b>,Equities,1,10,12,\n"
        r = portfolio.build_report("<script>alert(1)</script>", load(rows).holdings, AS_OF)
        page = rpt.render_html(r, company="<i>Co</i>")
        self.assertNotIn("<script>alert(1)</script>", page)
        self.assertNotIn("<b>Bold</b>", page)
        self.assertIn("&lt;script&gt;", page)

    def test_csv_formula_injection_neutralised(self):
        rows = "Ada,ABC,=HYPERLINK(\"http://x\"),Equities,1,10,12,\n"
        r = portfolio.build_report("Ada", load(rows).holdings, AS_OF)
        path = os.path.join(tempfile.mkdtemp(), "p.csv")
        rpt.write_positions_csv(r, path)
        with open(path, encoding="utf-8") as file:
            row = list(csv.reader(file))[1]
        self.assertTrue(row[1].startswith("'="))

    def test_html_is_complete_document(self):
        r = portfolio.build_report("Ada", load("Ada,ABC,A,Equities,1,10,12,\n").holdings, AS_OF)
        page = rpt.render_html(r)
        for expected in ["<!DOCTYPE html>", "Portfolio Report", "ABC", "</html>", "<svg", "not investment advice"]:
            self.assertIn(expected, page)


class CliTests(unittest.TestCase):
    def run_cli(self, *args):
        return cli.main(list(args))

    def test_sample_generate_end_to_end(self):
        folder = tempfile.mkdtemp()
        sample = os.path.join(folder, "sample.csv")
        out = os.path.join(folder, "out")
        self.assertEqual(self.run_cli("sample", "--output", sample), 0)
        self.assertEqual(self.run_cli("sample", "--output", sample), 1)  # refuses to overwrite
        self.assertEqual(self.run_cli("validate", sample, "--as-of", "2026-12-05"), 0)
        self.assertEqual(self.run_cli("generate", sample, "--out", out, "--as-of", "2026-12-05"), 0)
        files = sorted(os.listdir(out))
        self.assertIn("adaeze-nwosu_2026-12-05.html", files)
        self.assertIn("tunde-bakare_2026-12-05.csv", files)
        self.assertIn("summary_2026-12-05.csv", files)
        self.assertEqual(len(files), 7)

    def test_client_filter_and_formats(self):
        folder = tempfile.mkdtemp()
        sample = os.path.join(folder, "s.csv")
        out = os.path.join(folder, "out")
        self.run_cli("sample", "--output", sample)
        self.assertEqual(self.run_cli("generate", sample, "--out", out, "--client", "TUNDE BAKARE",
                                      "--formats", "html", "--as-of", "2026-12-05"), 0)
        self.assertEqual(sorted(os.listdir(out)), ["summary_2026-12-05.csv", "tunde-bakare_2026-12-05.html"])
        self.assertEqual(self.run_cli("generate", sample, "--out", out, "--client", "Nobody",
                                      "--as-of", "2026-12-05"), 1)

    def test_strict_mode_and_all_bad_file(self):
        path = write_csv(HEADER + "Ada,ABC,A,Equities,1,10,12,\nAda,BAD,B,Equities,x,10,12,\n")
        out = os.path.join(tempfile.mkdtemp(), "out")
        self.assertEqual(self.run_cli("generate", path, "--out", out, "--as-of", "2026-12-05", "--strict"), 1)
        self.assertFalse(os.path.exists(out))
        self.assertEqual(self.run_cli("generate", path, "--out", out, "--as-of", "2026-12-05"), 0)
        allbad = write_csv(HEADER + "Ada,BAD,B,Equities,x,10,12,\n")
        self.assertEqual(self.run_cli("generate", allbad, "--out", out, "--as-of", "2026-12-05"), 1)

    def test_missing_file_returns_error_code(self):
        self.assertEqual(self.run_cli("generate", "/no/such.csv"), 1)

    def test_bad_arguments_exit(self):
        for args in (["generate", "x.csv", "--formats", "pdf"], ["generate", "x.csv", "--currency", "NAIRA"],
                     ["generate", "x.csv", "--as-of", "yesterday"], ["generate", "x.csv", "--max-position", "0"]):
            with self.assertRaises(SystemExit):
                cli.build_parser().parse_args(args)

    def test_slug_collisions_get_unique_files(self):
        path = write_csv(HEADER + "A B,ABC,A,Equities,1,10,12,\nA-B,XYZ,B,Cash,1,5,5,\n")
        out = os.path.join(tempfile.mkdtemp(), "out")
        self.assertEqual(self.run_cli("generate", path, "--out", out, "--formats", "txt", "--as-of", "2026-12-05"), 0)
        self.assertEqual(len([f for f in os.listdir(out) if f.endswith(".txt")]), 2)

    def test_sample_data_is_clean(self):
        path = write_csv(SAMPLE_CSV)
        result = portfolio.load_holdings(path, AS_OF)
        self.assertEqual((len(result.errors), len(result.holdings)), (0, 11))


if __name__ == "__main__":
    unittest.main()
