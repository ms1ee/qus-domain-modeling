"""Project-wide configuration: file system paths, default model parameters and
helpers for reading and writing JSON configuration files."""

from __future__ import annotations

import json
from collections.abc import Mapping
from pathlib import Path
from typing import Any

# ---------------------------------------------------------------------------
# File system layout
# ---------------------------------------------------------------------------
PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"
RAW_DATA_FILE = DATA_DIR / "epidemic_data.xlsx"
CONFIG_DIR = PROJECT_ROOT / "config"
OUTPUT_DIR = PROJECT_ROOT / "output"
IMAGE_DIR = OUTPUT_DIR / "images"
FRAME_DIR = IMAGE_DIR / "spatial_spread_frames"
PROCESSED_DATA_DIR = OUTPUT_DIR / "data"
RESULTS_DIR = OUTPUT_DIR / "results"
REPORT_DIR = OUTPUT_DIR / "reports"

# ---------------------------------------------------------------------------
# Scientific constants
# ---------------------------------------------------------------------------
HUBEI_POPULATION = 58_500_000      # approximate population of Hubei Province
LATENT_WINDOW_DAYS = 10            # mean incubation window used to derive E(t) from data

# ---------------------------------------------------------------------------
# Default model parameters (PRD section 2)
# A value of None for S0 means "derived as N minus all other initial compartments".
# ---------------------------------------------------------------------------
SI_DEFAULTS: dict[str, Any] = {
    "N": 10000,
    "beta": 0.01,
    "r": 10,
    "S0": None,
    "I0": 1,
    "days": 200,
    "dt": 1.0,
}

SIR_DEFAULTS: dict[str, Any] = {
    "N": 10000,
    "beta": 0.05,
    "gamma": 0.1,
    "S0": None,
    "I0": 1,
    "R0": 0,          # initial number of recovered individuals
    "days": 100,
    "dt": 1.0,
}

SEIR_DEFAULTS: dict[str, Any] = {
    "N": 10000,
    "beta": 0.03,
    "sigma": 0.1,
    "gamma": 0.1,
    "S0": None,
    "E0": 0,
    "I0": 1,
    "R0": 0,
    "days": 160,
    "dt": 1.0,
    "latent_infectiousness": 0.0,   # relative infectiousness of exposed individuals
}

ISOLATION_SEIR_DEFAULTS: dict[str, Any] = {
    "N": HUBEI_POPULATION,
    "beta": 0.3,
    "sigma": 0.1,
    "gamma": 0.1,
    "q": 0.000001,        # isolation rate of susceptibles (S -> Sq)
    "deltaI": 0.13,       # hospitalisation rate (I -> H)
    "gammaI": 0.007,      # recovery rate of hospitalised individuals (H -> R)
    "lambda_val": 0.02,   # release rate of isolated susceptibles (Sq -> S)
    "deltaH": 0.05,       # release rate of isolated exposed individuals (Eq -> R)
    "alpha": 0.05,        # isolation rate of exposed individuals (E -> Eq)
    "S0": None,
    "E0": 200,
    "I0": 20,
    "Sq0": 0,
    "Eq0": 0,
    "H0": 0,
    "R0": 0,
    "days": 70,
    "dt": 0.5,
}

SPATIAL_DEFAULTS: dict[str, Any] = {
    "grid_size": 50,
    "num_individuals": 2500,
    "sigma": 2.0,                # Brownian motion intensity (cells per day)
    "beta": 0.04,                # transmission rate
    "sigma_rate": 0.2,           # E -> I progression rate
    "gamma": 0.1,                # I -> R recovery rate
    "v1": 1.0 / 5.0,             # exposed isolation rate
    "v2": 1.0 / 3.0,             # infectious isolation rate
    "isolation_duration": 14,    # days
    "days": 100,
    "dt": 1.0,
    "initial_infected": 10,
    "contact_radius": 1.0,       # length scale of the spatial transmission kernel
    "seed": 42,
}

# Named isolation strategies applied on top of SPATIAL_DEFAULTS.
ISOLATION_STRATEGIES: dict[str, dict[str, Any]] = {
    "no_isolation": {"v1": 0.0, "v2": 0.0, "isolation_duration": 14},
    "exposed_isolation": {"v1": 1.0 / 5.0, "v2": 0.0, "isolation_duration": 14},
    "infectious_isolation": {"v1": 0.0, "v2": 1.0 / 3.0, "isolation_duration": 14},
    "combined_isolation": {"v1": 1.0 / 5.0, "v2": 1.0 / 3.0, "isolation_duration": 14},
}

MAIN_ISOLATION_STRATEGY = "combined_isolation"


def merge_config(defaults: Mapping[str, Any],
                 overrides: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """Return a new dictionary with ``overrides`` applied on top of ``defaults``.

    Unknown keys are kept so that callers may pass extra settings.
    """
    if overrides is not None and not isinstance(overrides, Mapping):
        raise TypeError("configuration must be a mapping (dict) or None")
    merged = dict(defaults)
    if overrides:
        merged.update(overrides)
    return merged


def build_default_configuration() -> dict[str, Any]:
    """Collect all default parameter sets into one JSON-serialisable dictionary."""
    return {
        "si": dict(SI_DEFAULTS),
        "sir": dict(SIR_DEFAULTS),
        "seir": dict(SEIR_DEFAULTS),
        "isolation_seir": dict(ISOLATION_SEIR_DEFAULTS),
        "spatial": dict(SPATIAL_DEFAULTS),
        "isolation_strategies": {k: dict(v) for k, v in ISOLATION_STRATEGIES.items()},
    }


def load_json_config(path: str | Path) -> dict[str, Any]:
    """Load a JSON configuration file and return its top-level dictionary.

    Raises
    ------
    FileNotFoundError
        If the file does not exist.
    ValueError
        If the file is not valid JSON or its top level is not an object.
    """
    file_path = Path(path)
    if not file_path.is_file():
        raise FileNotFoundError(f"configuration file not found: {file_path}")
    try:
        data = json.loads(file_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ValueError(f"invalid JSON in {file_path}: {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError(f"configuration file {file_path} must contain a JSON object")
    return data


def save_json(data: Any, path: str | Path) -> Path:
    """Write ``data`` as indented JSON, creating parent directories if needed."""
    file_path = Path(path)
    file_path.parent.mkdir(parents=True, exist_ok=True)
    file_path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    return file_path


def ensure_output_directories() -> None:
    """Create every output and configuration directory used by the program."""
    for directory in (DATA_DIR, CONFIG_DIR, OUTPUT_DIR, IMAGE_DIR, FRAME_DIR,
                      PROCESSED_DATA_DIR, RESULTS_DIR, REPORT_DIR):
        directory.mkdir(parents=True, exist_ok=True)
