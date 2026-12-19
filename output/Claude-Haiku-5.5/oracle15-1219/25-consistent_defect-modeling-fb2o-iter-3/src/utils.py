"""Shared helpers: logging, directories, JSON export and numerical integration."""

import json
import logging
import math
import os
from typing import Callable, Mapping

import numpy as np

LOGGER_NAME = "epidemic"


def get_logger(name: str = LOGGER_NAME) -> logging.Logger:
    """Return a logger configured once with a stream handler."""
    logger = logging.getLogger(name)
    if not logger.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(
            logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s")
        )
        logger.addHandler(handler)
        logger.setLevel(logging.INFO)
        logger.propagate = False
    return logger


def ensure_dir(path: str) -> str:
    """Create a directory (with parents) if needed and return the path."""
    os.makedirs(path, exist_ok=True)
    return path


def save_json(data, path: str) -> None:
    """Write data as JSON, creating parent directories when needed."""
    parent = os.path.dirname(path)
    if parent:
        ensure_dir(parent)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=4, ensure_ascii=False)


def default_remainder(total, others: Mapping, fallback):
    """Return ``total`` minus the sum of the values in ``others``.

    If any value is not numeric, ``fallback`` is returned so that the
    validator can report the real problem.
    """
    try:
        return float(total) - sum(float(v) for v in others.values())
    except (TypeError, ValueError):
        return fallback


def steps_per_day(dt) -> int:
    """Return the number of integration sub-steps per simulated day.

    Raises:
        ValueError: if dt is not a number in (0, 1].
    """
    try:
        value = float(dt)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"time step dt must be a number, got {dt!r}") from exc
    if not math.isfinite(value) or not 0.0 < value <= 1.0:
        raise ValueError(f"time step dt must satisfy 0 < dt <= 1 day, got {value}")
    return max(1, int(round(1.0 / value)))


def rk4_integrate(
    rhs: Callable[[np.ndarray], np.ndarray], y0, days: int, dt: float
) -> np.ndarray:
    """Integrate dy/dt = rhs(y) with classical RK4 and sample once per day.

    Args:
        rhs: function returning the derivative vector for a state vector.
        y0: initial state (array-like).
        days: number of simulated days.
        dt: time step in days (0 < dt <= 1).

    Returns:
        Array of shape (days + 1, n_states); row k holds the state at day k.
    """
    n_days = int(round(float(days)))
    if n_days < 1:
        raise ValueError(f"simulation days must be >= 1, got {days}")
    sub_steps = steps_per_day(dt)
    h = 1.0 / sub_steps
    y = np.asarray(y0, dtype=float).copy()
    out = np.empty((n_days + 1, y.size), dtype=float)
    out[0] = y
    for day in range(1, n_days + 1):
        for _ in range(sub_steps):
            k1 = rhs(y)
            k2 = rhs(y + 0.5 * h * k1)
            k3 = rhs(y + 0.5 * h * k2)
            k4 = rhs(y + h * k3)
            y = y + (h / 6.0) * (k1 + 2.0 * k2 + 2.0 * k3 + k4)
            # Compartment counts can never be negative.
            y = np.maximum(y, 0.0)
        out[day] = y
    return out


def check_population_conservation(total, population, tolerance=1e-6, logger=None) -> bool:
    """Check that the compartment totals equal the population at every day."""
    arr = np.asarray(total, dtype=float)
    deviation = float(np.max(np.abs(arr - float(population))))
    ok = deviation <= tolerance * max(float(population), 1.0)
    if not ok and logger is not None:
        logger.warning(
            "population conservation violated: max deviation %.6g", deviation
        )
    return ok
