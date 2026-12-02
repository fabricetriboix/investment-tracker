"""Fill months a CSV skips: no cash flows, balance carried from the previous row."""

from __future__ import annotations

import pandas as pd

from investment_tracker.dates import period_range, to_period, to_yyyymm

NUMERIC_COLUMNS = ("contribution", "withdrawal", "distribution", "balance")
CASH_FLOW_COLUMNS = ("contribution", "withdrawal", "distribution")


def apply_opening_row(frame: pd.DataFrame) -> pd.DataFrame:
    """The earliest row is the opening balance: cash-flow columns are zero."""
    if frame.empty:
        return frame.copy()
    work = frame.sort_values("yearmonth").reset_index(drop=True)
    for column in CASH_FLOW_COLUMNS:
        if column in work.columns:
            work.loc[work.index[0], column] = 0.0
    return work


def fill_missing_months(frame: pd.DataFrame) -> pd.DataFrame:
    """Return a copy with every month between the first and last row present.

    A month the CSV skips is a month where nothing happened: no contributions,
    withdrawals or distributions, and the balance of the previous recorded
    row, so its return is 0%. The next recorded row holds everything since the
    previous one. The ``recorded`` column is False for the filled months.
    """
    if frame.empty:
        empty = frame.copy()
        for column in NUMERIC_COLUMNS:
            if column not in empty.columns:
                empty[column] = []
        empty["recorded"] = pd.Series(dtype=bool)
        return empty

    work = frame.copy()
    if "distribution" not in work.columns:
        work["distribution"] = 0.0
    work = apply_opening_row(work)
    work["_period"] = work["yearmonth"].map(to_period)
    work = work.sort_values("_period").drop_duplicates("_period", keep="last")
    work = work.set_index("_period")
    recorded = set(work.index)

    full_index = period_range(work.index.min(), work.index.max())
    work = work.reindex(full_index)
    work["recorded"] = [period in recorded for period in work.index]

    for column in NUMERIC_COLUMNS:
        work[column] = pd.to_numeric(work[column], errors="coerce")
    for column in CASH_FLOW_COLUMNS:
        work[column] = work[column].fillna(0.0)
    work["balance"] = work["balance"].ffill()

    work["yearmonth"] = [to_yyyymm(period) for period in work.index]
    work = work.reset_index(drop=True)
    work = apply_opening_row(work)
    return work[["yearmonth", *NUMERIC_COLUMNS, "recorded"]]
