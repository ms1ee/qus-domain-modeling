"""Parameter, time and initial-condition validation shared by the models.

Errors are raised as ValueError whose message starts with a category label
(e.g. 'parameter error', 'out-of-range parameter', 'incorrect time parameter',
'abnormal initial conditions', 'abnormal population value', 'edge case'), so the
caller can show the exact problem to the user.
"""

from __future__ import annotations

import math
import numbers

MAX_RATE = 10.0
MAX_POPULATION = 1.0e10
MAX_DAYS = 10000
INITIAL_TOLERANCE = 1e-6


def merge_config(defaults: dict, config: dict | None) -> dict:
    """Merge a user configuration on top of defaults (None means defaults only)."""
    if config is None:
        return dict(defaults)
    if not isinstance(config, dict):
        raise ValueError(
            f"parameter error: config must be a dict or None, got {type(config).__name__}"
        )
    merged = dict(defaults)
    merged.update(config)
    return merged


def check_number(name: str, value) -> float:
    """Ensure value is a finite real number and return it as float."""
    if isinstance(value, bool) or not isinstance(value, numbers.Real):
        raise ValueError(f"parameter error: '{name}' must be a real number, got {value!r}")
    number = float(value)
    if not math.isfinite(number):
        raise ValueError(f"parameter error: '{name}' must be finite, got {value!r}")
    return number


def check_non_negative(name: str, value) -> float:
    number = check_number(name, value)
    if number < 0:
        raise ValueError(f"parameter error: '{name}' must be non-negative, got {number:g}")
    return number


def check_positive(name: str, value) -> float:
    number = check_number(name, value)
    if number <= 0:
        raise ValueError(f"parameter error: '{name}' must be positive, got {number:g}")
    return number


def check_rate(name: str, value, upper: float = MAX_RATE) -> float:
    """Rates must be non-negative and not exceed a plausible upper bound."""
    number = check_non_negative(name, value)
    if number > upper:
        raise ValueError(
            f"out-of-range parameter: '{name}'={number:g} exceeds the plausible upper bound {upper:g}"
        )
    return number


def check_population(value) -> float:
    """Total population must be positive and below a plausible limit."""
    number = check_number("N", value)
    if number <= 0:
        raise ValueError(f"abnormal population value: N must be positive, got {number:g}")
    if number > MAX_POPULATION:
        raise ValueError(
            f"abnormal population value: N={number:g} exceeds the limit {MAX_POPULATION:g}"
        )
    return number


def check_time(days, dt) -> tuple[int, float]:
    """Validate the simulation length (integer days) and the step size dt (0 < dt <= 1)."""
    span = check_number("days", days)
    if span <= 0 or abs(span - round(span)) > 1e-9:
        raise ValueError(f"incorrect time parameter: days must be a positive integer, got {days}")
    if span > MAX_DAYS:
        raise ValueError(
            f"incorrect time parameter: days={int(round(span))} exceeds the limit {MAX_DAYS}"
        )
    step = check_number("dt", dt)
    if not 0 < step <= 1:
        raise ValueError(f"incorrect time parameter: dt must satisfy 0 < dt <= 1 day, got {step:g}")
    return int(round(span)), step


def check_initial_value(name: str, value) -> float:
    number = check_number(name, value)
    if number < 0:
        raise ValueError(
            f"abnormal initial conditions: '{name}' must be non-negative, got {number:g}"
        )
    return number


def resolve_s0(cfg: dict, population: float, other_keys: list, user_config: dict | None) -> float:
    """Return S0; if the user did not give S0, derive it as N minus the other compartments."""
    explicit = user_config is not None and user_config.get("S0") is not None
    if not explicit:
        others = sum(check_initial_value(key, cfg[key]) for key in other_keys)
        value = population - others
        if value < 0:
            raise ValueError(
                f"abnormal initial conditions: initial compartments ({others:g}) exceed N={population:g}"
            )
        return float(value)
    return check_initial_value("S0", cfg["S0"])


def check_initial_conditions(population: float, values: dict) -> None:
    """All compartments must be non-negative and sum to the total population."""
    total = 0.0
    for name, value in values.items():
        total += check_initial_value(name, value)
    if abs(total - population) > INITIAL_TOLERANCE * max(population, 1.0):
        raise ValueError(
            f"abnormal initial conditions: compartments sum to {total:g}, but N={population:g}"
        )
