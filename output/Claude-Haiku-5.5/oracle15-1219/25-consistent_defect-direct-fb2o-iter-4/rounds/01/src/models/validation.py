"""Parameter and state validation shared by all epidemic models.

Every check raises ``ValueError`` with a specific, human-readable message when
an anomaly is detected.  The categories covered are:

* non-numeric or non-finite parameters,
* negative parameters,
* out-of-range parameters,
* abnormal initial conditions (negative or not summing to N),
* incorrect time parameters (non-integer / non-positive days, bad dt),
* abnormal population values (N <= 0).
"""

from __future__ import annotations

import math
import numbers
from typing import Dict, List, Mapping

import numpy as np


def to_float(name: str, value) -> float:
    """Convert ``value`` to a finite float or raise ``ValueError``."""
    if isinstance(value, bool) or not isinstance(value, numbers.Real):
        raise ValueError(f"parameter '{name}' must be a real number, got {value!r}")
    result = float(value)
    if not math.isfinite(result):
        raise ValueError(f"parameter '{name}' must be finite, got {result}")
    return result


def check_population(N) -> float:
    """Validate the total population size."""
    value = to_float("N", N)
    if value <= 0:
        raise ValueError(f"abnormal population value: N must be positive, got {value:g}")
    return value


def check_rate(name: str, value) -> float:
    """Validate a non-negative rate or coefficient."""
    v = to_float(name, value)
    if v < 0:
        raise ValueError(f"negative parameter: '{name}' must be non-negative, got {v:g}")
    return v


def check_range(name: str, value, low: float, high: float) -> float:
    """Validate that a parameter lies in the closed interval [low, high]."""
    v = to_float(name, value)
    if v < low or v > high:
        raise ValueError(
            f"out-of-range parameter: '{name}' must lie in [{low:g}, {high:g}], got {v:g}"
        )
    return v


def check_initial_conditions(N: float, states: Mapping[str, object]) -> Dict[str, float]:
    """Validate initial compartment counts: non-negative and summing to N."""
    values: Dict[str, float] = {}
    for name, raw in states.items():
        x = to_float(name, raw)
        if x < 0:
            raise ValueError(f"abnormal initial condition: {name} = {x:g} is negative")
        values[name] = x
    total = sum(values.values())
    if abs(total - N) > 1e-6 * max(1.0, N):
        names = " + ".join(values)
        raise ValueError(
            f"abnormal initial conditions: {names} = {total:g} must equal N = {N:g}"
        )
    return values


def check_time(days, dt) -> tuple:
    """Validate the simulation length and step size.

    Returns
    -------
    tuple
        ``(days, dt)`` with ``days`` as ``int`` and ``dt`` as ``float``.
    """
    d = to_float("days", days)
    if d <= 0 or d != int(d):
        raise ValueError(f"incorrect time parameter: 'days' must be a positive integer, got {days}")
    step = to_float("dt", dt)
    if not (0.0 < step <= 1.0):
        raise ValueError(f"incorrect time parameter: 'dt' must satisfy 0 < dt <= 1 day, got {dt}")
    return int(d), step


def check_result_consistency(arrays: Mapping[str, np.ndarray],
                             keys: List[str],
                             N: float,
                             rel_tol: float = 1e-4) -> List[str]:
    """Return a list of consistency problems found in simulation output.

    An empty list means the results are consistent: no negative counts and
    the sum of the listed compartments stays equal to N within ``rel_tol``.
    """
    issues: List[str] = []
    total = np.zeros_like(np.asarray(arrays[keys[0]], dtype=float))
    for key in keys:
        values = np.asarray(arrays[key], dtype=float)
        if np.any(values < -1e-9):
            issues.append(f"negative values found in compartment '{key}'")
        if not np.all(np.isfinite(values)):
            issues.append(f"non-finite values found in compartment '{key}'")
        total = total + values
    deviation = float(np.max(np.abs(total - N)))
    if deviation > rel_tol * N:
        issues.append(f"population not conserved: max deviation {deviation:.6g}")
    return issues
