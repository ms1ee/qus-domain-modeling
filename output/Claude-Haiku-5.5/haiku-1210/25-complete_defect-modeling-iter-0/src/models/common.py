"""Shared helpers used by all model modules.

The helpers merge user configuration with defaults, validate scalar
parameters and integrate ordinary differential equations (ODEs) with the
solution sampled once per day.
"""

import math
from typing import Any, Callable, Dict, Optional, Sequence, Tuple

import numpy as np
from scipy.integrate import solve_ivp


def merge_config(defaults: Dict[str, Any], config: Optional[Dict[str, Any]],
                 allow_extra: bool = False) -> Dict[str, Any]:
    """Return a copy of defaults updated with the user configuration.

    Raises ValueError if config is not a dict, or contains unknown keys
    (unless allow_extra is True).
    """
    merged = dict(defaults)
    if config is None:
        return merged
    if not isinstance(config, dict):
        raise ValueError("configuration must be a dictionary or None")
    for key, value in config.items():
        if key not in defaults and not allow_extra:
            raise ValueError(f"unknown configuration key: {key}")
        merged[key] = value
    return merged


def check_number(name: str, value: Any, minimum: Optional[float] = None,
                 maximum: Optional[float] = None, strict: bool = False) -> float:
    """Convert value to a finite float and check its bounds.

    Raises ValueError on invalid input.
    """
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{name} must be a number, got {value!r}") from exc
    if not math.isfinite(number):
        raise ValueError(f"{name} must be a finite number, got {value!r}")
    if minimum is not None:
        bad = number <= minimum if strict else number < minimum
        if bad:
            operator = ">" if strict else ">="
            raise ValueError(f"{name} must be {operator} {minimum}, got {number}")
    if maximum is not None and number > maximum:
        raise ValueError(f"{name} must be <= {maximum}, got {number}")
    return number


def check_days(days: Any, dt: Any) -> Tuple[int, float]:
    """Validate the simulation length (integer days > 0) and the time step."""
    day_count = check_number("days", days, minimum=0, strict=True)
    if day_count != int(day_count):
        raise ValueError(f"days must be an integer, got {days!r}")
    step = check_number("dt", dt, minimum=0, strict=True)
    return int(day_count), step


def integrate_ode(rhs: Callable, y0: Sequence[float], days: int, dt: float,
                  args: tuple = ()) -> np.ndarray:
    """Integrate an ODE system and sample the solution at each integer day.

    Returns an array of shape (days + 1, n_states). Negative round-off values
    are clipped to zero. Raises RuntimeError if the solver fails.
    """
    initial = np.asarray(y0, dtype=float)
    if initial.ndim != 1 or not np.all(np.isfinite(initial)):
        raise ValueError("initial state must be a finite one-dimensional sequence")
    if days <= 0:
        raise ValueError("days must be positive")
    if dt <= 0:
        raise ValueError("dt must be positive")
    t_eval = np.arange(0, days + 1, dtype=float)
    solution = solve_ivp(rhs, (0.0, float(days)), initial, method="LSODA",
                         t_eval=t_eval, args=args, max_step=float(dt),
                         rtol=1e-8, atol=1e-10)
    if not solution.success:
        raise RuntimeError(f"ODE integration failed: {solution.message}")
    return np.clip(solution.y.T, 0.0, None)
