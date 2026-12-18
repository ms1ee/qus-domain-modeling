"""Validation helpers shared by the epidemic models.

Every ``check_*`` function returns a list of :class:`ValidationResult`. A failed
check carries one anomaly type and a specific human-readable message.
:func:`raise_on_errors` turns all failures into a single ``ValueError``.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Dict, List, Mapping, Optional

import numpy as np

ANOMALY_NONE = "none"
ANOMALY_NEGATIVE = "negative_value"
ANOMALY_OUT_OF_RANGE = "out_of_range"
ANOMALY_INITIAL = "abnormal_initial_condition"
ANOMALY_TIME = "incorrect_time_parameter"
ANOMALY_POPULATION = "abnormal_population"
ANOMALY_TYPE = "invalid_type"


@dataclass
class ValidationResult:
    """Outcome of one validation check."""

    anomalyType: str
    message: str
    isValid: bool


def _ok(message: str) -> ValidationResult:
    return ValidationResult(ANOMALY_NONE, message, True)


def _fail(anomaly: str, message: str) -> ValidationResult:
    return ValidationResult(anomaly, message, False)


def is_number(value: Any) -> bool:
    """Return True for finite real numbers (booleans are rejected)."""
    if isinstance(value, (bool, np.bool_)):
        return False
    if not isinstance(value, (int, float, np.integer, np.floating)):
        return False
    return math.isfinite(float(value))


def merge_config(defaults: Mapping[str, Any],
                 config: Optional[Mapping[str, Any]]) -> Dict[str, Any]:
    """Return a copy of ``defaults`` updated with ``config``.

    Args:
        defaults: Default parameter mapping.
        config: User overrides, or None to use the defaults.

    Raises:
        ValueError: If ``config`` is neither None nor a mapping.
    """
    if config is None:
        return dict(defaults)
    if not isinstance(config, Mapping):
        raise ValueError(
            f"config must be a dict or None, got {type(config).__name__}")
    merged = dict(defaults)
    merged.update(config)
    return merged


def check_population(N: Any) -> List[ValidationResult]:
    """Check that the total population is a positive integer."""
    if not is_number(N):
        return [_fail(ANOMALY_TYPE,
                      f"population N must be a finite number, got {N!r}")]
    if N <= 0:
        return [_fail(ANOMALY_POPULATION,
                      f"population N must be positive, got {N}")]
    if float(N) != int(N):
        return [_fail(ANOMALY_POPULATION,
                      f"population N must be an integer, got {N}")]
    return [_ok("population N")]


def check_rate(name: str, value: Any,
               upper: Optional[float] = None) -> List[ValidationResult]:
    """Check that a rate parameter is finite, non-negative and within ``upper``."""
    if not is_number(value):
        return [_fail(ANOMALY_TYPE,
                      f"{name} must be a finite number, got {value!r}")]
    if value < 0:
        return [_fail(ANOMALY_NEGATIVE,
                      f"{name} must be non-negative, got {value}")]
    if upper is not None and value > upper:
        return [_fail(ANOMALY_OUT_OF_RANGE,
                      f"{name} must not exceed {upper}, got {value}")]
    return [_ok(name)]


def check_time(days: Any, dt: Any) -> List[ValidationResult]:
    """Check the simulation length (positive integer days) and time step (0, 1]."""
    results: List[ValidationResult] = []
    if not is_number(days) or float(days) != int(float(days)) or days < 1:
        results.append(_fail(ANOMALY_TIME,
                             f"days must be a positive integer, got {days!r}"))
    if not is_number(dt) or dt <= 0 or dt > 1:
        results.append(_fail(ANOMALY_TIME,
                             f"dt must satisfy 0 < dt <= 1 day, got {dt!r}"))
    if not results:
        results.append(_ok("time settings"))
    return results


def check_compartments(N: Any, values: Mapping[str, Any]) -> List[ValidationResult]:
    """Check initial compartment counts: numeric, non-negative and summing to N."""
    results: List[ValidationResult] = []
    all_numeric = True
    for name, value in values.items():
        if not is_number(value):
            all_numeric = False
            results.append(_fail(ANOMALY_TYPE,
                                 f"initial {name} must be a finite number, got {value!r}"))
        elif value < 0:
            results.append(_fail(ANOMALY_INITIAL,
                                 f"initial {name} must be non-negative, got {value}"))
    if all_numeric and is_number(N):
        total = float(sum(values.values()))
        if abs(total - float(N)) > 1e-6:
            results.append(_fail(
                ANOMALY_INITIAL,
                f"initial compartments sum to {total:g}, which does not equal N={N}"))
    if not results:
        results.append(_ok("initial conditions"))
    return results


def collect_failures(results: List[ValidationResult]) -> List[ValidationResult]:
    """Return only the failed results."""
    return [r for r in results if not r.isValid]


def raise_on_errors(results: List[ValidationResult]) -> None:
    """Raise ``ValueError`` listing every failed check, if any."""
    failures = collect_failures(results)
    if failures:
        raise ValueError("invalid model configuration: "
                         + "; ".join(f.message for f in failures))


def safe_ratio(numerator: float, denominator: float) -> float:
    """Divide without raising ZeroDivisionError.

    Returns ``inf`` when the denominator is zero and the numerator is positive,
    and ``nan`` when both are zero.
    """
    if denominator == 0:
        return float("inf") if numerator > 0 else float("nan")
    return float(numerator) / float(denominator)
