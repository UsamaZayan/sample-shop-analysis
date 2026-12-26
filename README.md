# Sample Shop sales analysis

A year of orders from a small online shop in Arabic and English, cleaned, analysed and turned into the kind of report a client gets at the end.

**[Read the full report](https://usamazayan.github.io/sample-shop-analysis/report/)**

[![The first page of the sales report](report/preview.png)](https://usamazayan.github.io/sample-shop-analysis/report/)

The shop is made up and so are its orders. Problems were hidden in the data on purpose, so the analysis can be checked against the right answers.

## What's in the data

9,447 exported orders with the problems a real two-language shop has:

- Amounts, dates and phone numbers written in Arabic digits, such as ٣٩٫٠٠
- Dates written day first on the Arabic site and year first on the English one
- Six cities spelled 36 ways, such as Riyadh, Riyad, الرياض and رياض
- The same phone number written with +966, 00966 or 0
- Double-clicked orders counted twice, and staff test orders left in

The phone numbers use a prefix that isn't a mobile number in any of these countries.

## Run it yourself

You need Python 3.11 or newer.

```
pip install -r requirements.txt
python run_all.py
```

| File | What it does |
| --- | --- |
| `make_data.py` | Makes the messy export in `data/raw/` and the answers in `data/truth/` |
| `clean.py` | Cleans the export into a database and counts every change |
| `queries/` | The SQL behind each finding |
| `analyse.py` | Runs the queries and works out the findings, with ranges for the estimates |
| `check.py` | Compares the result with the answers |
| `build_report.py` | Writes the report |

- **The analysis never reads the answers.** Only `check.py` opens `data/truth/`.
- **Nothing is guessed.** A city or status the cleaning step doesn't know stops the run.
- **The totals have to add up.** Every dollar between the export and the real sales figure belongs to a counted change, or the run stops.

Built with the help of [Claude Code](https://claude.com/claude-code).
