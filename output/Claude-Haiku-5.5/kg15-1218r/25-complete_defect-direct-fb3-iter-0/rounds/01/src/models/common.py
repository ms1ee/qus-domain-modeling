"""Shared helpers for configuration merging and parameter validation."""

import math


def merge_config(defaults, config):
    """Return a new dict where ``config`` values override ``defaults``.

    Raises ValueError if ``config`` is neither None nor a dict.
    """
    if config is None:
        config = {}
    if not isinstance(config, dict):
        raise ValueError("config must be a dict or None")
    merged = dict(defaults)
    merged.update(config)
    return merged


def get_number(cfg, name, nonnegative=True, positive=False):
    """Read a finite float parameter from ``cfg`` and validate its sign."""
    value = cfg.get(name)
    if value is None or isinstance(value, bool):
        raise ValueError(f"parameter '{name}' is missing or not a number")
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"parameter '{name}' must be a number, got {value!r}") from exc
    if not math.isfinite(number):
        raise ValueError(f"parameter '{name}' must be finite")
    if positive and number <= 0:
        raise ValueError(f"parameter '{name}' must be greater than 0")
    if nonnegative and number < 0:
        raise ValueError(f"parameter '{name}' must be non-negative")
    return number


def get_count(cfg, name, minimum=0):
    """Read an integer-valued parameter from ``cfg`` with a lower bound."""
    number = get_number(cfg, name, nonnegative=True)
    if number != int(number):
        raise ValueError(f"parameter '{name}' must be an integer")
    if int(number) < minimum:
        raise ValueError(f"parameter '{name}' must be >= {minimum}")
    return int(number)


def resolve_susceptible(cfg, population, other_names):
    """Return the initial susceptible count.

    If ``S0`` is None in the configuration, it is derived as the population
    minus the other initial compartments named in ``other_names``.
    """
    if cfg.get("S0") is None:
        others = sum(get_number(cfg, name) for name in other_names)
        return float(population - others)
    return get_number(cfg, "S0")


def check_population(population, compartments):
    """Verify that initial compartments are non-negative and sum to N."""
    for name, value in compartments.items():
        if value < 0:
            raise ValueError(f"initial value of {name} is negative ({value:g})")
    total = sum(compartments.values())
    if abs(total - population) > 1e-6 * max(1.0, population):
        raise ValueError(
            f"initial compartments sum to {total:g}, but N={population:g}")
