"""Shared parameter validation and data integrity helpers."""

from __future__ import annotations

import math
import numbers
from typing import Any, Iterable, Mapping

import numpy as np
import pandas as pd


def merge_config(defaults: Mapping[str, Any], config: Mapping[str, Any] | None) -> dict:
    """Return a new dict with ``config`` values overriding ``defaults``.

    Extra keys in ``config`` are kept so that callers may pass additional
    information without breaking the model constructors.
    """
    merged = dict(defaults)
    if config is None:
        return merged
    if not isinstance(config, Mapping):
        raise ValueError(
            f"config must be a mapping or None, got {type(config).__name__}"
        )
    merged.update(config)
    return merged


def _as_real(name: str, value: Any) -> float:
    """Convert ``value`` to a finite float or raise ValueError."""
    if isinstance(value, bool) or not isinstance(value, numbers.Real):
        raise ValueError(f"{name} must be a real number, got {value!r}")
    value = float(value)
    if not math.isfinite(value):
        raise ValueError(f"{name} must be finite, got {value}")
    return value


def check_positive(name: str, value: Any) -> float:
    """Validate that ``value`` is a strictly positive real number."""
    v = _as_real(name, value)
    if v <= 0.0:
        raise ValueError(f"{name} must be positive, got {v}")
    return v


def check_nonnegative(name: str, value: Any) -> float:
    """Validate that ``value`` is a non-negative real number."""
    v = _as_real(name, value)
    if v < 0.0:
        raise ValueError(f"{name} must be non-negative, got {v}")
    return v


def check_probability(name: str, value: Any) -> float:
    """Validate that ``value`` lies in the closed interval [0, 1]."""
    v = check_nonnegative(name, value)
    if v > 1.0:
        raise ValueError(f"{name} must be in [0, 1], got {v}")
    return v


def check_count(name: str, value: Any, minimum: int = 0) -> int:
    """Validate that ``value`` is an integer not smaller than ``minimum``."""
    if isinstance(value, bool):
        raise ValueError(f"{name} must be an integer, got {value!r}")
    if isinstance(value, numbers.Integral):
        ivalue = int(value)
    elif isinstance(value, numbers.Real) and float(value).is_integer():
        ivalue = int(value)
    else:
        raise ValueError(f"{name} must be an integer, got {value!r}")
    if ivalue < minimum:
        raise ValueError(f"{name} must be >= {minimum}, got {ivalue}")
    return ivalue


def check_days(days: Any) -> int:
    """Validate the simulation length in days (a positive integer)."""
    return check_count("days", days, minimum=1)


def check_dt(dt: Any) -> int:
    """Validate a time step ``dt`` (in days) and return the steps per day.

    ``dt`` must be positive, at most one day, and its reciprocal must be an
    integer so that daily records fall exactly on integration steps.
    """
    value = check_positive("dt", dt)
    if value > 1.0 + 1e-12:
        raise ValueError(f"dt must not exceed 1 day, got {value}")
    steps = 1.0 / value
    n_steps = int(round(steps))
    if n_steps < 1 or abs(steps - n_steps) > 1e-9:
        raise ValueError(f"1/dt must be an integer number of steps per day, got dt={value}")
    return n_steps


def check_compartments(N: float, compartments: Mapping[str, Any], tol: float = 1e-6) -> None:
    """Check that initial compartments are non-negative and sum to ``N``."""
    total = 0.0
    for name, value in compartments.items():
        total += check_nonnegative(name, value)
    if abs(total - N) > tol * max(N, 1.0):
        raise ValueError(f"initial compartments sum to {total:g}, but N = {N:g}")


def check_finite_array(name: str, arr: Iterable[float]) -> np.ndarray:
    """Return ``arr`` as a float array, raising ValueError if not finite."""
    array = np.asarray(arr, dtype=float)
    if array.size == 0:
        raise ValueError(f"{name} is empty")
    if not np.all(np.isfinite(array)):
        raise ValueError(f"{name} contains non-finite values")
    return array


def validate_raw_dataframe(df: pd.DataFrame | None, required_columns: Iterable[str]) -> None:
    """Basic integrity checks on a raw data table."""
    if df is None:
        raise ValueError("data table is None")
    if df.empty:
        raise ValueError("data table is empty")
    missing = [c for c in required_columns if c not in df.columns]
    if missing:
        raise ValueError(f"missing required columns: {missing}")
