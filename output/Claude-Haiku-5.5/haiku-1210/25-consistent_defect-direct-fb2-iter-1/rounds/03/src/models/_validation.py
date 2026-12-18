"""Shared parameter validation helpers used by the epidemic models."""

from __future__ import annotations

import math
import numbers
from typing import Dict, List, Optional


def is_real_number(value) -> bool:
    """True for finite real numbers (bools are rejected)."""
    if isinstance(value, bool) or not isinstance(value, numbers.Real):
        return False
    return math.isfinite(float(value))


def check_number(name: str, value, errors: List[str],
                 nonnegative: bool = False, positive: bool = False) -> bool:
    """Check that value is a finite number, optionally >= 0 or > 0.

    Problems are appended to errors using messages that name the problem type
    (invalid value, negative parameter, abnormal population value).
    Returns True when the value is valid.
    """
    if not is_real_number(value):
        errors.append(f"invalid value: {name} must be a finite number, got {value!r}")
        return False
    if positive and value <= 0:
        errors.append(f"abnormal population value: {name} must be positive, got {value}")
        return False
    if nonnegative and value < 0:
        errors.append(f"negative parameter value: {name} must be >= 0, got {value}")
        return False
    return True


def check_time_parameters(days, dt, errors: List[str]) -> None:
    """Validate the simulation length (days) and step size (dt)."""
    if not is_real_number(days) or days <= 0 or float(days) != int(days):
        errors.append(f"incorrect time parameter: days must be a positive integer, got {days!r}")
    if not is_real_number(dt) or dt <= 0 or dt > 1:
        errors.append(f"incorrect time parameter: dt must lie in (0, 1], got {dt!r}")


def check_initial_conditions(initial: Dict[str, object], population: Optional[float],
                             errors: List[str]) -> None:
    """Validate initial compartment values: non-negative and summing to N."""
    numeric = True
    for name, value in initial.items():
        if not check_number(f"initial {name}", value, errors, nonnegative=True):
            numeric = False
    if numeric and population is not None:
        total = float(sum(float(v) for v in initial.values()))
        i0 = float(initial.get("I0", 0.0))
        if i0 > population:
            errors.append(f"abnormal initial conditions: I0={i0} exceeds population N={population}")
        if abs(total - population) > 1e-6 * max(1.0, abs(population)):
            errors.append(
                f"abnormal initial conditions: initial states sum to {total}, "
                f"but population N={population}"
            )


def raise_if_errors(errors: List[str], context: str) -> None:
    """Raise ValueError listing every detected problem."""
    if errors:
        raise ValueError(f"Invalid {context} parameters: " + "; ".join(errors))
