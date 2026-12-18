"""Project-wide paths, default model configurations and shared validation helpers.

This module has no dependency on other project modules, which avoids circular
imports. Every other module under ``src/`` imports from here.
"""

import json
import math
from pathlib import Path

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------
PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"
RAW_DATA_PATH = DATA_DIR / "epidemic_data.xlsx"
OUTPUT_DIR = PROJECT_ROOT / "output"
IMAGES_DIR = OUTPUT_DIR / "images"
FRAMES_DIR = IMAGES_DIR / "spatial_spread_frames"
PROCESSED_DIR = OUTPUT_DIR / "data"
RESULTS_DIR = OUTPUT_DIR / "results"
REPORTS_DIR = OUTPUT_DIR / "reports"
CONFIG_DIR = PROJECT_ROOT / "config"
MODEL_CONFIG_PATH = CONFIG_DIR / "model_config.json"

# ---------------------------------------------------------------------------
# Data and analysis constants
# ---------------------------------------------------------------------------
HUBEI_POPULATION = 59_270_000
INCUBATION_DAYS = 5
SPATIAL_FRAME_INTERVAL = 5

# ---------------------------------------------------------------------------
# Default model configurations (PRD values where the PRD gives them)
# ---------------------------------------------------------------------------
SI_CONFIG = {
    "N": 10000,
    "beta": 0.01,
    "r": 10,
    "S0": 9999,
    "I0": 1,
    "days": 200,
    "dt": 1.0,
}

SIR_CONFIG = {
    "N": 10000,
    "beta": 0.05,
    "gamma": 0.1,
    "S0": 9999,
    "I0": 1,
    "R0": 0,  # initial recovered count
    "days": 100,
    "dt": 1.0,
}

SEIR_CONFIG = {
    "N": 10000,
    "beta": 0.03,
    "sigma": 0.1,
    "gamma": 0.1,
    "S0": 9999,
    "E0": 0,
    "I0": 1,
    "R0": 0,  # initial recovered count
    "days": 160,
    "dt": 1.0,
}

# Rates of the lambda_val, deltaH and alpha transitions are not given by the
# PRD; the values below are documented defaults. A rate of 0 disables a transition.
ISOLATION_SEIR_CONFIG = {
    "N": 10000,
    "beta": 0.25,
    "sigma": 0.2,
    "gamma": 0.1,
    "q": 0.000001,
    "deltaI": 0.13,
    "gammaI": 0.007,
    "lambda_val": 0.05,
    "deltaH": 0.10,
    "alpha": 0.05,
    "S0": 9999,
    "E0": 0,
    "I0": 1,
    "Sq0": 0,
    "Eq0": 0,
    "H0": 0,
    "R0": 0,
    "days": 70,
    "dt": 1.0,
}

SPATIAL_CONFIG = {
    "grid_size": 50,
    "num_individuals": 2500,
    "sigma": 2.0,
    "beta": 0.04,
    "sigma_rate": 0.2,
    "gamma": 0.1,
    "v1": 1.0 / 5.0,
    "v2": 1.0 / 3.0,
    "isolation_duration": 14,
    "days": 200,
    "dt": 1.0,
    "initial_infected": 10,
    "seed": 42,
}

DEFAULT_CONFIGS = {
    "SI": SI_CONFIG,
    "SIR": SIR_CONFIG,
    "SEIR": SEIR_CONFIG,
    "ISOLATION_SEIR": ISOLATION_SEIR_CONFIG,
    "SPATIAL_BROWNIAN": SPATIAL_CONFIG,
}


# ---------------------------------------------------------------------------
# Configuration helpers
# ---------------------------------------------------------------------------
def merge_config(defaults, config):
    """Return a new dict with ``config`` values overriding ``defaults``.

    Raises ValueError if ``config`` is neither None nor a dict.
    """
    if config is None:
        return dict(defaults)
    if not isinstance(config, dict):
        raise ValueError(
            f"configuration must be a dict or None, got {type(config).__name__}"
        )
    merged = dict(defaults)
    merged.update(config)
    return merged


# ---------------------------------------------------------------------------
# Parameter validation helpers (raise ValueError on invalid input)
# ---------------------------------------------------------------------------
def _as_float(name, value):
    """Convert ``value`` to a finite float or raise ValueError."""
    if isinstance(value, bool):
        raise ValueError(f"{name} must be a number, got bool")
    try:
        number = float(value)
    except (TypeError, ValueError):
        raise ValueError(f"{name} must be a number, got {value!r}") from None
    if not math.isfinite(number):
        raise ValueError(f"{name} must be finite, got {value!r}")
    return number


def check_positive(name, value):
    """Validate that ``value`` is a finite number > 0."""
    number = _as_float(name, value)
    if number <= 0.0:
        raise ValueError(f"{name} must be > 0, got {value!r}")
    return number


def check_nonnegative(name, value):
    """Validate that ``value`` is a finite number >= 0."""
    number = _as_float(name, value)
    if number < 0.0:
        raise ValueError(f"{name} must be >= 0, got {value!r}")
    return number


def check_probability(name, value):
    """Validate that ``value`` lies in the closed interval [0, 1]."""
    number = _as_float(name, value)
    if not 0.0 <= number <= 1.0:
        raise ValueError(f"{name} must lie in [0, 1], got {value!r}")
    return number


def check_days(value):
    """Validate a simulation length: an integer >= 1."""
    number = _as_float("days", value)
    if number < 1.0 or not number.is_integer():
        raise ValueError(f"days must be an integer >= 1, got {value!r}")
    return int(number)


def check_count(name, value, allow_zero=False):
    """Validate an integer count (>= 1, or >= 0 when ``allow_zero``)."""
    number = _as_float(name, value)
    minimum = 0.0 if allow_zero else 1.0
    if number < minimum or not number.is_integer():
        raise ValueError(f"{name} must be an integer >= {int(minimum)}, got {value!r}")
    return int(number)


def check_time_step(value):
    """Validate a time step in days: 0 < dt <= 1."""
    number = check_positive("dt", value)
    if number > 1.0:
        raise ValueError(f"dt must not exceed 1 day, got {value!r}")
    return number


def check_compartments(total, compartments, tol=1e-6):
    """Check that non-negative compartment values sum to the population ``total``.

    Returns a dict of validated float values keyed like ``compartments``.
    """
    total = check_positive("N", total)
    values = {key: check_nonnegative(key, val) for key, val in compartments.items()}
    compartment_sum = sum(values.values())
    if abs(compartment_sum - total) > tol * total:
        raise ValueError(
            f"initial compartments sum to {compartment_sum}, but N = {total}"
        )
    return values


# ---------------------------------------------------------------------------
# File helpers
# ---------------------------------------------------------------------------
def save_json(data, path):
    """Write ``data`` as UTF-8 JSON, creating parent directories as needed."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2, ensure_ascii=False)
    return path


def load_json(path):
    """Read a JSON file and return its contents.

    Raises ValueError for malformed JSON and OSError for missing files.
    """
    with open(path, "r", encoding="utf-8") as handle:
        try:
            return json.load(handle)
        except json.JSONDecodeError as exc:
            raise ValueError(f"invalid JSON in {path}: {exc}") from exc


def ensure_output_dirs():
    """Create every output directory listed in the PRD output structure."""
    for directory in (IMAGES_DIR, FRAMES_DIR, PROCESSED_DIR, RESULTS_DIR, REPORTS_DIR):
        directory.mkdir(parents=True, exist_ok=True)


def save_default_configs(path=MODEL_CONFIG_PATH):
    """Write all default model configurations to a JSON file."""
    return save_json(DEFAULT_CONFIGS, path)
