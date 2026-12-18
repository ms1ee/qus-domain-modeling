"""Validation helpers for parameters, input data and simulation results."""

from __future__ import annotations

import logging
import math
from collections.abc import Mapping, Sequence

import numpy as np

logger = logging.getLogger(__name__)


def check_number(name, value, minimum=None, maximum=None, strict_min=False):
    """Return ``value`` as a float after checking it is finite and in range.

    Raises ValueError with a descriptive message on any violation.
    """
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{name} must be a number, got {value!r}") from exc
    if not math.isfinite(number):
        raise ValueError(f"{name} must be finite, got {value!r}")
    if minimum is not None:
        if strict_min and number <= minimum:
            raise ValueError(
                f"{name} must be greater than {minimum}, got {number:g}")
        if not strict_min and number < minimum:
            raise ValueError(f"{name} must be >= {minimum}, got {number:g}")
    if maximum is not None and number > maximum:
        raise ValueError(f"{name} must be <= {maximum}, got {number:g}")
    return number


def check_positive_int(name, value):
    """Return ``value`` as a positive integer (raises ValueError otherwise)."""
    number = check_number(name, value, minimum=0, strict_min=True)
    if abs(number - round(number)) > 1e-9:
        raise ValueError(f"{name} must be an integer, got {value!r}")
    return int(round(number))


def check_fraction(name, value):
    """Return ``value`` as a float in [0, 1]."""
    return check_number(name, value, minimum=0.0, maximum=1.0)


def check_population(total, compartments, tol=1e-6):
    """Check that the initial compartments add up to the total population.

    ``compartments`` maps compartment names to initial counts.
    """
    total = check_number("total population N", total, minimum=0,
                         strict_min=True)
    parts = {name: check_number(name, value, minimum=0)
             for name, value in compartments.items()}
    current = sum(parts.values())
    if abs(current - total) > tol * max(1.0, total):
        raise ValueError(
            f"initial compartments sum to {current:g}, but N = {total:g}")
    return parts


def check_result_consistency(arrays, compartments=None, total=None,
                             rel_tol=1e-4):
    """Check simulation output for non-finite values, negatives and mass loss.

    Returns a list of issue strings (empty when everything is consistent) and
    logs each issue as a warning.
    """
    issues = []
    scale = max(float(total), 1.0) if total else 1.0
    for name, values in arrays.items():
        arr = np.asarray(values, dtype=float)
        if not np.all(np.isfinite(arr)):
            issues.append(f"{name} contains non-finite values")
            continue
        if arr.size and arr.min() < -rel_tol * scale:
            issues.append(f"{name} has negative values (min {arr.min():.3g})")
    if total is not None and compartments:
        parts = [np.asarray(arrays[c], dtype=float)
                 for c in compartments if c in arrays]
        if parts:
            deviation = float(np.max(np.abs(sum(parts) - float(total))))
            if deviation > rel_tol * scale:
                issues.append(
                    "compartments deviate from N by up to "
                    f"{deviation:.3g}")
    for issue in issues:
        logger.warning("result check: %s", issue)
    return issues


def check_sequence_lengths(name_to_values: Mapping[str, Sequence]):
    """Ensure all named sequences have the same length; return that length."""
    lengths = {name: len(values) for name, values in name_to_values.items()}
    if len(set(lengths.values())) > 1:
        raise ValueError(f"series have different lengths: {lengths}")
    return next(iter(lengths.values())) if lengths else 0
