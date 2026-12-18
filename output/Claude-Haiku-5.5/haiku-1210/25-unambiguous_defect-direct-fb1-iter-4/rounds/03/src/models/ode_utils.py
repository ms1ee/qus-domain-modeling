"""Shared validation helpers and the ODE integration routine used by the models."""

import math

import numpy as np
from scipy.integrate import solve_ivp


def to_float(name, value):
    """Convert ``value`` to a finite float, raising ValueError otherwise."""
    if isinstance(value, bool):
        raise ValueError(f"{name} must be a number, got boolean {value!r}")
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{name} must be a number, got {value!r}") from exc
    if not math.isfinite(number):
        raise ValueError(f"{name} must be finite, got {value!r}")
    return number


def check_nonnegative(name, value):
    """Validate that a parameter is a finite, non-negative number."""
    number = to_float(name, value)
    if number < 0:
        raise ValueError(f"{name} must be non-negative, got {value!r}")
    return number


def check_positive(name, value):
    """Validate that a parameter is a finite, strictly positive number."""
    number = to_float(name, value)
    if number <= 0:
        raise ValueError(f"{name} must be positive, got {value!r}")
    return number


def check_time_settings(days, dt):
    """Validate the simulation horizon and step; return (integer days, dt)."""
    days_value = check_positive("days", days)
    dt_value = check_positive("dt", dt)
    if dt_value > days_value:
        raise ValueError(f"dt ({dt}) must not exceed days ({days})")
    return max(1, int(round(days_value))), dt_value


def check_population_split(N, **compartments):
    """Ensure the initial compartment counts do not exceed the population."""
    total = sum(compartments.values())
    if total > N * (1.0 + 1e-9):
        raise ValueError(f"initial compartments sum to {total}, which exceeds N={N}")


def integrate_ode(rhs, y0, days, dt):
    """Integrate dy/dt = rhs(t, y) and sample the solution at each integer day.

    Returns an array of shape (days + 1, n_states). Negative values produced by
    numerical error are clipped to zero so that counts stay physical.
    """
    n_days = int(days)
    t_eval = np.arange(n_days + 1, dtype=float)
    solution = solve_ivp(
        rhs,
        (0.0, float(n_days)),
        np.asarray(y0, dtype=float),
        method="LSODA",
        t_eval=t_eval,
        max_step=float(dt),
        rtol=1e-6,
        atol=1e-8,
    )
    if not solution.success or solution.y.shape[1] != n_days + 1:
        raise RuntimeError(f"ODE integration failed: {solution.message}")
    return np.clip(solution.y.T, 0.0, None)
