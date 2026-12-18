"""Shared helpers for the epidemic models: input validation and fixed-step RK4 integration.

Validation messages start with an anomaly category so that the cause of an error is
explicit. Categories used across the package:

    [negative value]            a parameter or initial value is negative
    [out-of-range parameter]    a parameter lies outside its admissible range
    [abnormal initial condition] initial compartments are invalid or inconsistent
    [time parameter error]      days/dt are not valid time settings
    [abnormal population]       the total population N is not a positive number
    [invalid value]             a value is not a finite real number
"""
from __future__ import annotations

import math
from typing import Callable, Iterable, List, Mapping, Optional, Sequence

import numpy as np

SUM_TOLERANCE = 1e-6


def is_real_number(value) -> bool:
    """Return True if ``value`` is a finite real number (bools are rejected)."""
    if isinstance(value, bool):
        return False
    if not isinstance(value, (int, float, np.integer, np.floating)):
        return False
    return math.isfinite(float(value))


def check_population(N, errors: List[str]) -> None:
    """Validate the total population N."""
    if not is_real_number(N):
        errors.append(f"[abnormal population] N must be a finite number, got {N!r}")
    elif N <= 0:
        errors.append(f"[abnormal population] N must be positive, got {N}")


def check_non_negative(params: Mapping[str, object], errors: List[str]) -> None:
    """Validate that every named parameter is a finite, non-negative number."""
    for name, value in params.items():
        if not is_real_number(value):
            errors.append(f"[invalid value] parameter {name} must be a finite number, got {value!r}")
        elif value < 0:
            errors.append(f"[negative value] parameter {name} must be non-negative, got {value}")


def check_time_parameters(days, dt, errors: List[str]) -> None:
    """Validate the simulation length (days) and step size (dt, in days)."""
    if not is_real_number(days):
        errors.append(f"[time parameter error] days must be a finite number, got {days!r}")
    elif days <= 0 or not float(days).is_integer():
        errors.append(f"[time parameter error] days must be a positive integer, got {days}")
    if not is_real_number(dt):
        errors.append(f"[time parameter error] dt must be a finite number, got {dt!r}")
    elif dt <= 0:
        errors.append(f"[time parameter error] dt must be positive, got {dt}")
    elif dt > 1:
        errors.append(f"[time parameter error] dt must not exceed 1 day, got {dt}")


def check_initial_conditions(N, states: Mapping[str, object], errors: List[str]) -> None:
    """Validate initial compartment values: finite, non-negative, <= N and summing to N."""
    all_valid = True
    n_valid = is_real_number(N) and N > 0
    for name, value in states.items():
        if not is_real_number(value):
            errors.append(f"[abnormal initial condition] {name} must be a finite number, got {value!r}")
            all_valid = False
        elif value < 0:
            errors.append(f"[negative value] initial value {name} must be non-negative, got {value}")
            all_valid = False
        elif n_valid and value > N:
            errors.append(f"[out-of-range parameter] initial value {name}={value} exceeds N={N}")
            all_valid = False
    if all_valid and n_valid:
        total = float(sum(float(v) for v in states.values()))
        if abs(total - float(N)) > SUM_TOLERANCE * max(1.0, float(N)):
            errors.append(
                f"[abnormal initial condition] initial compartments sum to {total:g}, "
                f"which does not equal N={float(N):g}"
            )


def raise_if_errors(errors: Sequence[str]) -> None:
    """Raise ``ValueError`` listing all collected validation errors."""
    if errors:
        raise ValueError("invalid model parameters: " + " | ".join(errors))


def merge_config(defaults: Mapping, config: Optional[Mapping], other_compartments: Iterable[str] = ()) -> dict:
    """Merge a user configuration over defaults.

    If ``S0`` is not supplied it is derived as ``N`` minus the other compartments,
    so that configurations such as ``{"N": 5000}`` remain consistent.
    """
    if config is None:
        config = {}
    if not isinstance(config, Mapping):
        raise ValueError("[invalid value] config must be a mapping (dict) of parameters")
    merged = dict(defaults)
    merged.update(config)
    if "S0" not in config:
        if is_real_number(merged.get("N")):
            others = [merged[k] for k in other_compartments if is_real_number(merged.get(k, 0))]
            merged["S0"] = merged["N"] - sum(others)
        else:
            merged["S0"] = float("nan")
    return merged


def clip_nonnegative(y: np.ndarray) -> np.ndarray:
    """Projection used after each integration step to avoid tiny negative values."""
    return np.maximum(y, 0.0)


def steps_per_day(dt: float) -> int:
    """Number of integration sub-steps per day for a step size ``dt`` (in days)."""
    return max(1, int(round(1.0 / float(dt))))


def rk4_integrate(
    deriv: Callable[[np.ndarray], np.ndarray],
    y0: Sequence[float],
    days: int,
    dt: float,
    project: Optional[Callable[[np.ndarray], np.ndarray]] = None,
) -> np.ndarray:
    """Integrate an autonomous ODE system with classical RK4.

    The state is recorded once per day, so the returned array has shape
    ``(days + 1, n_states)`` and row ``k`` corresponds to day ``k``.
    """
    y = np.array(y0, dtype=float)
    n_sub = steps_per_day(dt)
    h = 1.0 / n_sub
    days = int(days)
    out = np.empty((days + 1, y.size), dtype=float)
    out[0] = y
    for day in range(1, days + 1):
        for _ in range(n_sub):
            k1 = deriv(y)
            k2 = deriv(y + 0.5 * h * k1)
            k3 = deriv(y + 0.5 * h * k2)
            k4 = deriv(y + h * k3)
            y = y + (h / 6.0) * (k1 + 2.0 * k2 + 2.0 * k3 + k4)
            if project is not None:
                y = project(y)
        out[day] = y
    return out
