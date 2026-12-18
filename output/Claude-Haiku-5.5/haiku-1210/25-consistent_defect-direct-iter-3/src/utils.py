"""Shared helpers: logging, parameter validation and small file utilities."""

import logging
import math
from pathlib import Path

import numpy as np


def get_logger(name):
    """Return a module logger with a console handler attached exactly once."""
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


logger = get_logger(__name__)


def ensure_dir(path):
    """Create a directory (and parents) if needed and return it as a Path."""
    directory = Path(path)
    directory.mkdir(parents=True, exist_ok=True)
    return directory


def write_lines(path, lines):
    """Write a list of strings to a UTF-8 text file, one line each."""
    file_path = Path(path)
    ensure_dir(file_path.parent)
    file_path.write_text("\n".join(str(line) for line in lines) + "\n", encoding="utf-8")
    return file_path


def merge_config(defaults, config):
    """Merge a user configuration dict over defaults; None means use defaults."""
    merged = dict(defaults)
    if config is None:
        return merged
    if not isinstance(config, dict):
        raise ValueError(f"config must be a dict or None, got {type(config).__name__}")
    merged.update(config)
    return merged


def to_float(name, value):
    """Convert a value to a finite float, raising a descriptive ValueError otherwise."""
    if isinstance(value, bool):
        raise ValueError(f"{name} must be a number, got boolean {value!r}")
    try:
        result = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{name} must be a number, got {value!r}") from exc
    if not math.isfinite(result):
        raise ValueError(f"{name} must be a finite number, got {value!r}")
    return result


def check_range(name, value, low, high):
    """Check low <= value <= high and return the float value."""
    v = to_float(name, value)
    if v < low or v > high:
        if low == 0 and v < 0:
            raise ValueError(f"{name} must be non-negative, got {v}")
        raise ValueError(f"{name}={v} is out of range [{low}, {high}]")
    return v


def check_positive(name, value):
    """Check value > 0 and return the float value."""
    v = to_float(name, value)
    if v <= 0:
        raise ValueError(f"{name} must be positive, got {v}")
    return v


def check_non_negative(name, value):
    """Check value >= 0 and return the float value."""
    v = to_float(name, value)
    if v < 0:
        raise ValueError(f"{name} must be non-negative, got {v}")
    return v


def check_days(days):
    """Check that the simulation length is a positive integer number of days."""
    v = to_float("days", days)
    if v < 1 or v != math.floor(v):
        raise ValueError(f"days must be a positive integer, got {days}")
    return int(v)


def check_dt(dt):
    """Check that the time step (in days) satisfies 0 < dt <= 1."""
    v = to_float("dt", dt)
    if not 0 < v <= 1:
        raise ValueError(f"dt must satisfy 0 < dt <= 1 day, got {dt}")
    return v


def check_population_split(total, parts):
    """Check that every compartment is non-negative and the parts sum to total."""
    for name, value in parts.items():
        check_non_negative(name, value)
    summed = sum(parts.values())
    if abs(summed - total) > 1e-6 * max(1.0, total):
        raise ValueError(
            f"initial conditions {parts} sum to {summed}, but population N={total}"
        )


def check_conservation(arrays, total, label):
    """Verify that the compartments in arrays add up to total at every time point."""
    summed = np.zeros_like(np.asarray(arrays[0], dtype=float))
    for array in arrays:
        summed = summed + np.asarray(array, dtype=float)
    deviation = float(np.max(np.abs(summed - total)))
    if deviation > 1e-6 * max(1.0, total):
        logger.warning("%s: conservation check failed (max deviation %.3g)", label, deviation)
        return False
    return True
