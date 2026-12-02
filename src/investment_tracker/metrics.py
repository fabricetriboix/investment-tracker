"""Performance statistics that strip contributions, withdrawals and distributions.

Monthly price return
--------------------
Contributions and withdrawals are treated as happening at the start of the
month, so the gain is measured against the capital invested for the month:

    capital_t = balance_{t-1} + contribution_t - withdrawal_t
    r_t = (balance_t - contribution_t + withdrawal_t - balance_{t-1}) / capital_t

The ending ``balance`` is the account value after that month's cash flows and
paid-out distributions. Distributions are **not** added back, so the 10,000
growth series is a price-return (capital appreciation) path, not a
total-return path. Income that is reinvested never appears in
``distribution`` and instead moves ``balance``, which is reflected in r_t.

The opening row has no return. A month in which nothing is held and nothing
moves has no return either. When an account is closed (it ends the month at
zero) and capital_t is not positive, the month is measured against
balance_{t-1} + contribution_t. Any other month whose capital is not positive
raises ReturnError.

Groups of accounts (folders, buckets) combine monthly returns weighted by
capital_t; see combine_returns.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

INDEX_START = 10_000.0
# Amounts are money; differences far below a cent are float noise, not capital.
_ZERO = 1e-6


class ReturnError(ValueError):
    """A month whose start-of-month capital is zero or negative, so it has no return."""


def _month_return(
    yearmonth: int, previous: float, contribution: float, withdrawal: float, balance: float
) -> tuple[float, float]:
    """(return, capital) for one month; NaN when there is nothing to measure."""
    nothing = float("nan"), float("nan")
    if any(pd.isna(value) for value in (previous, contribution, withdrawal, balance)):
        return nothing
    if all(abs(value) < _ZERO for value in (previous, contribution, withdrawal, balance)):
        return nothing
    gain = balance - contribution + withdrawal - previous
    capital = previous + contribution - withdrawal
    if capital < _ZERO:
        if abs(balance) < _ZERO and previous + contribution >= _ZERO:
            capital = previous + contribution
        else:
            raise ReturnError(
                f"{yearmonth}: previous balance {previous:,.2f} + contributions {contribution:,.2f}"
                f" − withdrawals {withdrawal:,.2f} = {previous + contribution - withdrawal:,.2f},"
                f" which is not above zero, and the month ends with a balance of {balance:,.2f}."
                " The monthly return can't be calculated."
            )
    return gain / capital, capital


def monthly_returns_with_capital(frame: pd.DataFrame) -> pd.DataFrame:
    """Monthly return and start-of-month capital, indexed by yearmonth.

    The first row is the opening balance, so its return and capital are NaN.
    Raises ReturnError for a month that cannot be measured.
    """
    if frame.empty:
        empty = pd.DataFrame({"return": pd.Series(dtype=float), "capital": pd.Series(dtype=float)})
        empty.index.name = "yearmonth"
        return empty

    work = frame.sort_values("yearmonth").reset_index(drop=True)
    returns: list[float] = [float("nan")]
    capitals: list[float] = [float("nan")]
    for previous, row in zip(work["balance"].iloc[:-1], work.iloc[1:].itertuples(index=False)):
        value, capital = _month_return(
            int(row.yearmonth),
            float(previous),
            float(row.contribution),
            float(row.withdrawal),
            float(row.balance),
        )
        returns.append(value)
        capitals.append(capital)
    result = pd.DataFrame(
        {"return": returns, "capital": capitals},
        index=pd.Index([int(value) for value in work["yearmonth"]], name="yearmonth"),
    )
    return result


def monthly_price_returns(frame: pd.DataFrame) -> pd.Series:
    """Return monthly price returns indexed by yearmonth (first month is NaN)."""
    if frame.empty:
        return pd.Series(dtype=float)
    returns = monthly_returns_with_capital(frame)["return"]
    returns.name = "return"
    return returns


def combine_returns(parts: list[pd.DataFrame]) -> pd.DataFrame:
    """Capital-weighted average of monthly returns, with the capital summed.

    Each part is indexed by yearmonth with ``return`` and ``capital`` columns.
    Months where no part has a return are NaN.
    """
    index = sorted({int(value) for part in parts for value in part.index})
    weighted = pd.Series(0.0, index=index, dtype=float)
    capital = pd.Series(0.0, index=index, dtype=float)
    for part in parts:
        aligned = part.reindex(index)
        valid = aligned["return"].notna() & (aligned["capital"] > 0)
        weighted += (aligned["return"] * aligned["capital"]).where(valid, 0.0)
        capital += aligned["capital"].where(valid, 0.0)
    has_capital = capital > 0
    result = pd.DataFrame(
        {
            "return": (weighted / capital.where(has_capital)).where(has_capital),
            "capital": capital.where(has_capital),
        }
    )
    result.index.name = "yearmonth"
    return result


def growth_of_index(returns: pd.Series, start: float = INDEX_START) -> pd.Series:
    """Compound monthly returns into a growth-of-10,000 series."""
    if returns.empty:
        return pd.Series(dtype=float)
    growth = pd.Series(index=returns.index, dtype=float)
    value = start
    for yearmonth, ret in returns.items():
        if pd.isna(ret):
            growth.loc[yearmonth] = value
        else:
            value = value * (1.0 + float(ret))
            growth.loc[yearmonth] = value
    growth.name = "index"
    return growth


def _window_slice(series: pd.Series, months: int | None) -> pd.Series:
    series = series.dropna()
    if months is None or len(series) <= months:
        return series
    return series.iloc[-months:]


def cagr(returns: pd.Series, months: int | None = None) -> float | None:
    """Compounded annual growth rate from monthly price returns."""
    window = _window_slice(returns, months)
    if window.empty:
        return None
    total = float((1.0 + window).prod())
    n = len(window)
    if n <= 0 or total <= 0:
        return None
    return total ** (12.0 / n) - 1.0


def volatility(returns: pd.Series, months: int | None = None) -> float | None:
    """Annualised standard deviation of monthly returns (* sqrt(12)).

    Target volatilities in the config are annual figures (for example 15%),
    so the displayed statistic is annualised. The underlying series is the
    sample standard deviation of monthly price returns.
    """
    window = _window_slice(returns, months)
    if len(window) < 2:
        return None
    monthly_std = float(window.std(ddof=1))
    if np.isnan(monthly_std):
        return None
    return monthly_std * np.sqrt(12.0)


def max_drawdown(index: pd.Series, months: int | None = None) -> float | None:
    """Maximum peak-to-trough decline, as a negative fraction (e.g. -0.23)."""
    if index.empty:
        return None
    work = index.dropna()
    if months is not None and len(work) > months + 1:
        # Keep one extra point so a drawdown can start at the window edge.
        work = work.iloc[-(months + 1) :]
    if work.empty:
        return None
    running_peak = work.cummax()
    drawdown = work / running_peak - 1.0
    value = float(drawdown.min())
    if np.isnan(value):
        return None
    return value


def skip_opening_row(frame: pd.DataFrame) -> pd.DataFrame:
    """Drop the opening-balance row (earliest yearmonth) from income stats."""
    if frame.empty or len(frame) < 2:
        return frame.iloc[0:0].copy() if not frame.empty else frame.copy()
    return frame.sort_values("yearmonth").iloc[1:]


def mean_yield_ratio(frame: pd.DataFrame, months: int | None = None) -> float | None:
    """Simple average of distribution / balance over the window."""
    if frame.empty:
        return None
    work = skip_opening_row(frame)
    if work.empty:
        return None
    if months is not None:
        work = work.tail(months)
    balances = work["balance"].replace(0, np.nan)
    ratios = work["distribution"] / balances
    ratios = ratios.dropna()
    if ratios.empty:
        return None
    return float(ratios.mean())


def mean_distribution_amount(frame: pd.DataFrame, months: int | None = None) -> float | None:
    if frame.empty:
        return None
    work = skip_opening_row(frame)
    if work.empty:
        return None
    if months is not None:
        work = work.tail(months)
    if work.empty:
        return None
    return float(work["distribution"].mean())


def trailing_income(frame: pd.DataFrame, months: int = 12) -> float:
    if frame.empty:
        return 0.0
    work = skip_opening_row(frame)
    if work.empty:
        return 0.0
    work = work.sort_values("yearmonth").tail(months)
    return float(work["distribution"].sum())


@dataclass(frozen=True)
class PeriodStats:
    label: str
    months: int | None
    cagr: float | None
    volatility: float | None
    max_drawdown: float | None
    mean_yield_pct: float | None
    mean_yield_amount: float | None


PERIODS: tuple[tuple[str, int | None], ...] = (
    ("3 months", 3),
    ("6 months", 6),
    ("12 months", 12),
    ("Since beginning", None),
)


def account_stats(
    frame: pd.DataFrame, include_yield: bool = True, include_returns: bool = True
) -> list[PeriodStats]:
    """Statistics per period. Raises ReturnError unless include_returns is False."""
    returns = monthly_price_returns(frame) if include_returns else pd.Series(dtype=float)
    index = growth_of_index(returns)
    stats: list[PeriodStats] = []
    for label, months in PERIODS:
        stats.append(
            PeriodStats(
                label=label,
                months=months,
                cagr=cagr(returns, months),
                volatility=volatility(returns, months),
                max_drawdown=max_drawdown(index, months),
                mean_yield_pct=mean_yield_ratio(frame, months) if include_yield else None,
                mean_yield_amount=mean_distribution_amount(frame, months) if include_yield else None,
            )
        )
    return stats
