"""Input validation, parameter checks, and result consistency checks."""

from __future__ import annotations

import math
from collections.abc import Mapping
from typing import Any

import numpy as np
import pandas as pd

REQUIRED_RAW_COLUMNS: tuple[str, ...] = (
    "date",
    "cumulative_confirmed",
    "cumulative_deaths",
    "cumulative_recovered",
)


def merge_config(defaults: Mapping[str, Any], config: Mapping[str, Any] | None) -> dict[str, Any]:
    """Return a copy of ``defaults`` updated with the user supplied ``config``."""
    merged = dict(defaults)
    if config is None:
        return merged
    if not isinstance(config, Mapping):
        raise ValueError(f"config must be a mapping, got {type(config).__name__}")
    merged.update(config)
    return merged


def ensure_number(name: str, value: Any) -> float:
    """Convert ``value`` to a finite float or raise ValueError."""
    if isinstance(value, bool):
        raise ValueError(f"{name} must be a number, got bool")
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{name} must be a number, got {value!r}") from exc
    if not math.isfinite(number):
        raise ValueError(f"{name} must be finite, got {value!r}")
    return number


def ensure_positive(name: str, value: Any) -> float:
    """Return ``value`` as float after checking it is strictly positive."""
    number = ensure_number(name, value)
    if number <= 0:
        raise ValueError(f"{name} must be positive, got {value!r}")
    return number


def ensure_nonnegative(name: str, value: Any) -> float:
    """Return ``value`` as float after checking it is non-negative."""
    number = ensure_number(name, value)
    if number < 0:
        raise ValueError(f"{name} must be non-negative, got {value!r}")
    return number


def ensure_positive_int(name: str, value: Any) -> int:
    """Return ``value`` as a strictly positive integer."""
    number = ensure_number(name, value)
    if not number.is_integer() or number <= 0:
        raise ValueError(f"{name} must be a positive integer, got {value!r}")
    return int(number)


def ensure_compartments_within_population(population: float, compartments: Mapping[str, Any]) -> None:
    """Check that all compartments are non-negative and sum to at most the population."""
    total = 0.0
    for name, value in compartments.items():
        total += ensure_nonnegative(name, value)
    if total > population * (1.0 + 1e-9) + 1e-9:
        raise ValueError(
            f"initial compartments sum to {total}, exceeding population {population}"
        )


def check_series_consistency(
    series: Mapping[str, np.ndarray],
    population: float | None = None,
    tol: float = 1e-6,
) -> list[str]:
    """Return a list of human readable problems found in simulated or processed series."""
    issues: list[str] = []
    scale = float(population) if population else 1.0
    for name, values in series.items():
        arr = np.asarray(values, dtype=float)
        if arr.size == 0:
            issues.append(f"{name} is empty")
            continue
        if not np.all(np.isfinite(arr)):
            issues.append(f"{name} contains non-finite values")
        if np.any(arr < -tol * scale):
            issues.append(f"{name} has negative values")
    if population is not None and all(key in series for key in ("S", "E", "I", "R")):
        total = sum(np.asarray(series[key], dtype=float) for key in ("S", "E", "I", "R"))
        deviation = float(np.max(np.abs(total - population)))
        if deviation > 1e-3 * float(population):
            issues.append(f"S+E+I+R deviates from population by up to {deviation:.4g}")
    return issues


def check_raw_dataframe(df: pd.DataFrame | None) -> list[str]:
    """Check the integrity of the standardised raw COVID-19 table.

    Returns a list of issues. An empty list means the table passed all checks.
    """
    if df is None or df.empty:
        return ["table is empty"]
    issues: list[str] = []
    for column in REQUIRED_RAW_COLUMNS:
        if column not in df.columns:
            issues.append(f"missing column: {column}")
    if issues:
        return issues
    if df["date"].isna().any():
        issues.append("date: missing values present")
    for column in REQUIRED_RAW_COLUMNS[1:]:
        series = pd.to_numeric(df[column], errors="coerce")
        n_missing = int(series.isna().sum())
        if n_missing:
            issues.append(f"{column}: {n_missing} missing or non-numeric values")
        clean = series.dropna()
        if (clean < 0).any():
            issues.append(f"{column}: negative values")
        if not clean.is_monotonic_increasing:
            issues.append(f"{column}: cumulative values decrease")
    return issues
