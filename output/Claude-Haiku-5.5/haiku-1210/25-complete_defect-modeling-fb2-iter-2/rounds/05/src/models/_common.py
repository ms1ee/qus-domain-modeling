"""Shared helpers for the model classes: config merging, parameter checks and
ODE integration."""

from __future__ import annotations

import math
from typing import Callable, Mapping, Optional, Sequence, Tuple

import numpy as np
from scipy.integrate import solve_ivp


def merge_config(
    defaults: Mapping[str, object],
    config: Optional[Mapping[str, object]],
) -> dict:
    """Return a new dict where values from ``config`` override ``defaults``.

    Raises:
        ValueError: if ``config`` is neither None nor a mapping.
    """
    if config is None:
        return dict(defaults)
    if not isinstance(config, Mapping):
        raise ValueError(
            f"config must be a mapping or None, got {type(config).__name__}"
        )
    merged = dict(defaults)
    merged.update(config)
    return merged


def check_number(
    name: str,
    value: object,
    *,
    positive: bool = False,
    non_negative: bool = False,
    upper: Optional[float] = None,
) -> float:
    """Validate a real-valued parameter and return it as float."""
    if isinstance(value, bool) or not isinstance(
        value, (int, float, np.integer, np.floating)
    ):
        raise ValueError(f"{name} must be a real number, got {value!r}")
    number = float(value)
    if not math.isfinite(number):
        raise ValueError(f"{name} must be finite, got {number}")
    if positive and number <= 0:
        raise ValueError(f"{name} must be > 0, got {number}")
    if non_negative and number < 0:
        raise ValueError(f"{name} must be >= 0, got {number}")
    if upper is not None and number > upper:
        raise ValueError(f"{name} must be <= {upper}, got {number}")
    return number


def check_int(name: str, value: object, minimum: int = 0) -> int:
    """Validate an integer-valued parameter and return it as int."""
    if isinstance(value, bool):
        raise ValueError(f"{name} must be an integer, got {value!r}")
    if isinstance(value, (float, np.floating)) and float(value).is_integer():
        value = int(value)
    if not isinstance(value, (int, np.integer)):
        raise ValueError(f"{name} must be an integer, got {value!r}")
    if int(value) < minimum:
        raise ValueError(f"{name} must be >= {minimum}, got {int(value)}")
    return int(value)


def check_time_settings(days: object, dt: object) -> Tuple[int, float]:
    """Validate the simulation length (days) and the integration step (dt)."""
    return check_int("days", days, 1), check_number("dt", dt, positive=True)


def check_population_split(total: int, parts: Mapping[str, int]) -> None:
    """Ensure the initial compartment counts do not exceed the population."""
    assigned = sum(parts.values())
    if assigned > total:
        raise ValueError(
            f"initial compartments sum to {assigned}, exceeding population {total}"
        )


def integrate_ode(
    rhs: Callable[[float, Sequence[float]], Sequence[float]],
    y0: Sequence[float],
    days: int,
    dt: float,
) -> np.ndarray:
    """Integrate an ODE system and return one state row per day (days + 1 rows).

    Args:
        rhs: right-hand side f(t, y).
        y0: initial state.
        days: number of simulated days.
        dt: maximum internal step size in days.

    Returns:
        Array of shape (days + 1, n_compartments), clipped at zero.

    Raises:
        RuntimeError: if the integrator fails.
    """
    initial = np.asarray(y0, dtype=float)
    t_eval = np.arange(days + 1, dtype=float)
    try:
        solution = solve_ivp(
            rhs,
            (0.0, float(days)),
            initial,
            method="LSODA",
            t_eval=t_eval,
            max_step=float(dt),
            rtol=1e-8,
            atol=1e-9,
        )
    except Exception as exc:  # pragma: no cover - defensive wrapper
        raise RuntimeError(f"ODE integration raised an error: {exc}") from exc
    if not solution.success:
        raise RuntimeError(f"ODE integration failed: {solution.message}")
    return np.clip(solution.y.T, 0.0, None)
