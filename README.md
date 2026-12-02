# Investment Tracker

This is my first project entirely vibe-coded. Please feel free to use it to track your own investments.

Desktop app that reads monthly account CSV files and shows portfolio, bucket and per-account performance. It is a native PySide6 (Qt 6) application — it does not use a browser.

Python is the right stack here. The files you already keep are tabular time series; pandas is the natural way to fill gaps, compute returns and roll windows. Qt gives a real desktop window on Ubuntu, with the same code running on macOS and Windows.

## CSV format

Put one file per account in a directory. The file name is `ACCOUNT CURRENCY.csv`, where `CURRENCY` is the three-letter code:

- `US Brokerage USD.csv`
- `UK Stocks ISA GBP.csv`

The first data row is always the **opening balance**. Cash-flow columns on that row are stored as zero; only `balance` is the starting AUM. Later rows are monthly activity.

There are two file types, detected from the header:

| Type | Header | Meaning |
| --- | --- | --- |
| **Distribution** | includes `distribution` | Income is paid out of the account and recorded each month |
| **Accumulation** | no `distribution` column | Income is reinvested; it is not recorded separately |

Common columns:

| Column | Meaning |
| --- | --- |
| `yearmonth` | Month as `YYYYMM` (for example `202403`) |
| `contribution` | Cash paid **into** the account that month |
| `withdrawal` | Cash taken **out** of the account that month |
| `distribution` | Interest, dividends and other income **paid out** (distribution files only) |
| `balance` | End-of-month value, or opening AUM on the first row |

Conventions used by the metrics:

- Ending `balance` includes that month’s contributions and is already after withdrawals and paid-out distributions.
- Income that is reinvested must **not** be listed under `distribution`; use an accumulation file instead. It simply shows up in `balance`.
- A month missing between two rows counts as a month where nothing happened: no contributions, withdrawals or distributions, and the balance of the previous row. If you skip months, the next row must hold the totals since the previous row (see [How returns are calculated](#how-returns-are-calculated)). The table on each account tab shows the CSV as stored.
- The app forces cash-flow columns on the earliest row to zero when you load a file.

## What the app shows

1. **Dashboard** — portfolio net worth in the reporting currency (USD by default), a table of bucket size and returns (12 months, 5 years, 10 years) next to their targets, a second table of yield/income (when any account pays distributions), volatility and maximum drawdown, a **Net worth** chart, per-bucket tables of each folder’s actual vs target weight and its returns (12 months, 5 years, 10 years), and a **Bucket balances** chart. Accumulation-only portfolios omit the income KPI and the yield/income columns.
2. **Configuration** — CSV directory, reporting currency, buckets with their target size and optional targets (return, income yield, volatility, maximum drawdown), and a **Folders** table where each folder is assigned to a bucket and given a target % of that bucket.
3. **One tab per account** — type label (Accumulation or Distribution), an editable **Folder** box (pick an existing folder or type a new name; saved immediately), a read-only view of the CSV, currency, growth of 10,000 in that currency, and a statistics table for 3 / 6 / 12 months and since beginning. Distribution tabs include a Distribution column and income-yield statistics. Accumulation tabs do not. Change figures in the CSV on disk and press `F5` to reload.

The 10,000 chart is a **price-return** path: contributions, withdrawals and distributions are stripped out so it answers “how would a lump sum have moved?” The first plotted point is the opening balance (index = 10,000); returns start the following month.

Volatility is the sample standard deviation of monthly price returns, annualised with √12 so it is comparable to typical annual targets (for example 15%). Maximum drawdown is the worst peak-to-trough decline of that same 10,000 series.

## How returns are calculated

Returns measure the investments themselves: adding 1,000 to an account is not a gain, and taking 1,000 out is not a loss.

**Account, each month.** Contributions and withdrawals are treated as arriving at the start of the month, so they take part in that month’s growth:

```text
return = (balance − contributions + withdrawals − previous balance)
         / (previous balance + contributions − withdrawals)
```

The denominator is the money invested during the month, called its capital below. The opening row has no return, so an opening balance never counts as gain. Paid-out distributions are not added back (see the [cash-flow example](#cash-flow-example)).

**Several months.** Monthly returns are compounded into the 10,000 path. The 12-month, 5-year and 10-year returns are annualised (CAGR) over the months available in that window, and volatility and drawdown come from the same path.

**Folders and buckets.** A folder’s monthly return is the average of its accounts’ returns, weighted by each account’s capital that month. A bucket’s monthly return is the same average over its folders, which equals treating all the bucket’s money as one account. On the dashboard, amounts are converted to the reporting currency first, so folder and bucket figures include currency movements. Each account tab measures the account in its own currency.

**Missing months.** A month with no row returns 0%: nothing was added or taken out and the balance did not change. When you skip months, record the totals since the previous row in the next row. For example, after skipping two months of 250 contributions, the next row shows 750. That row’s return then covers the whole gap, including any currency movement during it. A file that ends before the others is treated the same way for the later months.

**Closing an account.** A month that withdraws everything and ends at 0 is measured against the previous balance plus contributions. For example, 50,000 that grows to 50,500 and is then withdrawn in full shows +1%. Later months, with nothing held and nothing moved, have no return.

**Months that can’t be measured.** If previous balance + contributions − withdrawals is 0 or less, but the month still ends with money in the account, the return is undefined. This usually means a contribution is missing from the CSV or a withdrawal is mistyped. The dashboard lists the account, month and figures in its red banner. It shows “—” for the returns, volatility and drawdown of that account’s folder and bucket, and other buckets are unaffected. The account tab shows the same message in red.

## Currency conversion

Spot and historical month-end rates come from **[Frankfurter](https://frankfurter.dev/)** (`https://api.frankfurter.dev/v1`), a free API of European Central Bank reference rates. No API key is required. Rates are cached in `~/.config/investment-tracker/fx_cache.json` so the app still works offline after a successful fetch.

Frankfurter covers the major currencies (USD, EUR, GBP, CAD, JPY, AUD, CHF, and the other ECB-quoted currencies). Codes it does not know (for example a mistyped `CHD`) produce a single warning; the app does not fire a request per month. If a rate is missing, the dashboard explains that in a banner.

Alternatives if you later need broader coverage: the ECB SDW itself, or [Open Exchange Rates](https://openexchangerates.org/) (free tier, API key).

## Configuration file

Saved at `~/.config/investment-tracker/config.yaml` on Linux, macOS and Windows (`Path.home() / ".config" / "investment-tracker"`). It stores the CSV directory, reporting currency, buckets and folders.

Investments are grouped in three layers: a **bucket** contains **folders**, and a folder contains **accounts**. Buckets carry a target share of the portfolio; folders carry a target share of their bucket. An account with no folder, or in a folder with no bucket, is reported under “Unassigned”. A folder is removed when its last account leaves it.

```yaml
buckets:
  - name: Equities
    target_allocation: 65.0   # % of portfolio
    target_return: 8.0
folders:
  - name: Global equity
    bucket: Equities          # null = unassigned
    target_allocation: 65.0   # % of its bucket
    accounts: [US Brokerage, Workplace 401k]
```

Config files from earlier versions listed accounts directly under each bucket. That list is ignored: bucket targets are kept, but accounts start without a folder until you assign one.

## Run locally

Ubuntu 24.04 (and any current Linux, macOS or Windows with Python 3.11+):

```bash
python3 -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
pip install -e .
python -m investment_tracker
```

`pip install -e .` is optional. From the repo root you can also run:

```bash
PYTHONPATH=src python -m investment_tracker
```

On Ubuntu 24.04, Qt also needs a few system libraries if they are not already installed:

```bash
sudo apt install libegl1 libgl1 libxcb-cursor0 libxkbcommon-x11-0 libxcb-xkb1
```

On first launch the app points at the `examples/` folder in this repo (sample accounts in USD, GBP, CAD and EUR) and writes a starter config with Equities / Income / Cash buckets. Workplace 401k and Canada TFSA are accumulation files; the others pay distributions. Change the directory on the Configuration tab to use your own files.

Keyboard: `F5` reloads the CSV directory.

## Tests

```bash
pip install pytest
python -m pytest
```

## Cash-flow example

Opening balance 10,000 at the end of January. In February you contributed 500, withdrew 100, received 20 of dividends paid out, and the ending balance is 10,480:

return = (10,480 − 500 + 100 − 10,000) / (10,000 + 500 − 100) = 80 / 10,400 ≈ 0.77%.

The 20 of dividends is **not** added back, so it does not lift the 10,000 chart; it does lift mean income yield on a distribution account.
