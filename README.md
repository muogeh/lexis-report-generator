# Lexis Report Generator

An automated portfolio report generator for Lexis Investment. It reads a CSV of client holdings, validates it, calculates portfolio metrics and produces a professional report for every client in one run: an HTML report (print-ready, can be saved as PDF), a plain-text report and a CSV of positions, plus a summary CSV across all clients.

It uses only the Python standard library.

## Features
- **Batch reports:** one command creates reports for every client in the file
- **Metrics:** market value, cost, gain or loss, return %, average cost, position weights and allocation by asset class
- **Multiple purchase lots:** several rows for the same ticker are combined into one position with a weighted average cost
- **Alerts:** concentration limits per position and per asset class, deep losses and a zero-value portfolio
- **Highlights:** best and weakest performer
- **HTML report:** a self-contained page with an allocation chart, positions table and print styles. Open it in a browser, choose Print, then Save as PDF
- **Safe input handling:** invalid rows are skipped and reported with their line numbers, never silently ignored
- **Exact money maths:** uses Python's Decimal type, not floating-point numbers
- **Security:** all text is escaped in HTML, and spreadsheet formula injection is blocked in CSV output
- 37 unit tests

## Requirements
Python 3.8 or newer. No packages to install.

## Quick start
```bash
python3 main.py sample                       # writes sample_portfolio.csv (invented data)
python3 main.py validate sample_portfolio.csv
python3 main.py generate sample_portfolio.csv
```
Then open the files in the `reports` folder, starting with an `.html` file.

## Your data file
A CSV with a header row. Column names are not case sensitive, and common alternatives are accepted (for example `symbol`, `qty`, `cost_price`).

| Column | Required | Notes |
|---|---|---|
| `client` | No | Rows are grouped per client. If missing, the client is called "Portfolio" |
| `ticker` | Yes | Letters, digits, `.` or `-`, up to 15 characters. Stored in uppercase |
| `name` | No | Security name |
| `asset_class` | Yes | For example Equities, Fixed Income, Real Estate, Cash |
| `quantity` | Yes | Greater than zero. Fractions are allowed |
| `purchase_price` | Yes | Price per unit, greater than zero |
| `current_price` | Yes | Price per unit, zero or more |
| `purchase_date` | No | `YYYY-MM-DD` or `DD/MM/YYYY`, not later than the report date |

Numbers may contain commas and a currency symbol (`1,250.50`, `₦1,250.50`).

Example:
```csv
client,ticker,name,asset_class,quantity,purchase_price,current_price,purchase_date
Adaeze Nwosu,SAVFOOD,Savanna Foods Plc,Equities,12000,18.50,24.10,2024-03-12
Adaeze Nwosu,SAVFOOD,Savanna Foods Plc,Equities,8000,21.00,24.10,2025-06-30
Adaeze Nwosu,FGN2030,FGN Bond 2030,Fixed Income,500,950.00,982.50,2025-01-15
```

Save the file as CSV UTF-8. In Excel: File, Save As, CSV UTF-8.

## Commands
```bash
python3 main.py sample [--output FILE] [--force]
python3 main.py validate FILE [--as-of YYYY-MM-DD]
python3 main.py generate FILE [options]
```

Options for `generate`:

| Option | Meaning | Default |
|---|---|---|
| `--out FOLDER` | Output folder | `reports` |
| `--formats html,csv,txt` | Which files to create | all three |
| `--client "NAME"` | Only this client | all clients |
| `--currency CODE` | NGN, USD, GBP, EUR or any 3-letter code | `NGN` |
| `--as-of YYYY-MM-DD` | Report date | today |
| `--company "NAME"` | Name shown on the report | Lexis Investment |
| `--max-position N` | Alert when one position exceeds N% | 25 |
| `--max-class N` | Alert when one asset class exceeds N% | 50 |
| `--strict` | Stop if any row is invalid | off |

Examples:
```bash
python3 main.py generate clients.csv --currency USD --formats html
python3 main.py generate clients.csv --client "Adaeze Nwosu" --max-position 20
python3 main.py generate clients.csv --as-of 2026-12-31 --out reports/year-end
```

## Output files
For each client, named `<client>_<date>`:
- `.html`: the formatted report
- `.txt`: a plain-text version for emails
- `.csv`: one row per position

Plus `summary_<date>.csv` with one row per client.

## How the numbers are calculated
- Cost = quantity x purchase price. Market value = quantity x current price
- Gain or loss = market value - cost
- Return % = gain or loss / cost x 100 (shown as n/a when cost is zero)
- Weight % = position value / total portfolio value x 100
- Average cost of a position = total cost of all its lots / total quantity
- Percentages are rounded to 2 decimal places, so displayed weights may not add up to exactly 100

## Run the tests
```bash
python3 -m unittest -v
```

## Project structure
- `portfolio.py`: CSV loading, validation and calculations
- `report.py`: HTML, text and CSV output
- `main.py`: command-line interface
- `sample_data.py`: invented sample data
- `test_lexis.py`: unit tests

## Known limitations
- Prices come from your file. The tool does not fetch live market prices
- One currency per run
- Returns are simple returns against cost, not time-weighted or annualised
- Dividends, fees and sales are not modelled
- Reports are for information only and are not investment advice
