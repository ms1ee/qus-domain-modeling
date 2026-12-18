"""Project paths and default parameter configurations taken from the PRD."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, Optional

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------
PROJECT_ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = PROJECT_ROOT / "data"
EPIDEMIC_EXCEL_PATH = DATA_DIR / "epidemic_data.xlsx"
CONFIG_DIR = PROJECT_ROOT / "config"

OUTPUT_DIR = PROJECT_ROOT / "output"
IMAGES_DIR = OUTPUT_DIR / "images"
SPATIAL_FRAMES_DIR = IMAGES_DIR / "spatial_spread_frames"
PROCESSED_DATA_DIR = OUTPUT_DIR / "data"
RESULTS_DIR = OUTPUT_DIR / "results"
REPORTS_DIR = OUTPUT_DIR / "reports"

# ---------------------------------------------------------------------------
# Data-related constants
# ---------------------------------------------------------------------------
# Hubei Province population used to derive the susceptible compartment.
POPULATION_HUBEI = 58_500_000
# Length (days) of the incubation window used to estimate the exposed compartment.
INCUBATION_DAYS = 5

# ---------------------------------------------------------------------------
# Model configurations (PRD section 2)
# ---------------------------------------------------------------------------
SI_CONFIG: Dict[str, Any] = {
    "N": 10000,
    "beta": 0.01,
    "r": 10.0,
    "S0": 9999.0,
    "I0": 1.0,
    "days": 200,
    "dt": 0.1,
}

SIR_CONFIG: Dict[str, Any] = {
    "N": 10000,
    "beta": 0.05,
    "gamma": 0.1,
    "S0": 9999.0,
    "I0": 1.0,
    "R0": 0.0,
    "days": 100,
    "dt": 0.1,
}

SEIR_CONFIG: Dict[str, Any] = {
    "N": 10000,
    "beta": 0.03,
    "sigma": 0.1,
    "gamma": 0.1,
    "r": 20.0,
    "S0": 9999.0,
    "E0": 0.0,
    "I0": 1.0,
    "R0": 0.0,
    "days": 160,
    "dt": 0.1,
    "latent_infectious": 0.0,
}

_ISOLATION_POPULATION = 58_500_000
ISOLATION_CONFIG: Dict[str, Any] = {
    "N": _ISOLATION_POPULATION,
    "beta": 0.5,
    "sigma": 0.1,
    "gamma": 0.1,
    "q": 0.000001,
    "deltaI": 0.13,
    "gammaI": 0.007,
    "lambda_val": 0.02,
    "deltaH": 0.1,
    "alpha": 0.05,
    "S0": _ISOLATION_POPULATION - 120.0,
    "E0": 100.0,
    "I0": 20.0,
    "Sq0": 0.0,
    "Eq0": 0.0,
    "H0": 0.0,
    "R0": 0.0,
    "days": 70,
    "dt": 0.1,
}

SPATIAL_CONFIG: Dict[str, Any] = {
    "grid_size": 50,
    "num_individuals": 2500,
    "sigma": 2.0,
    "beta": 0.04,
    "sigma_rate": 0.1,
    "gamma": 0.1,
    "v1": 1.0 / 5.0,
    "v2": 1.0 / 3.0,
    "isolation_duration": 14,
    "days": 100,
    "dt": 1.0,
    "initial_infected": 50,
    "transmission_distance_threshold": 4.0,
    "seed": 42,
}

ALL_CONFIGS: Dict[str, Dict[str, Any]] = {
    "SI": SI_CONFIG,
    "SIR": SIR_CONFIG,
    "SEIR": SEIR_CONFIG,
    "ISOLATION_SEIR": ISOLATION_CONFIG,
    "SPATIAL_BROWNIAN": SPATIAL_CONFIG,
}


def ensure_output_dirs() -> None:
    """Create every output directory required by the PRD output structure."""
    for directory in (
        OUTPUT_DIR,
        IMAGES_DIR,
        SPATIAL_FRAMES_DIR,
        PROCESSED_DATA_DIR,
        RESULTS_DIR,
        REPORTS_DIR,
        CONFIG_DIR,
    ):
        directory.mkdir(parents=True, exist_ok=True)


def save_json_config(path, config: Dict[str, Any]) -> Path:
    """Store a configuration dictionary as a JSON file."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("w", encoding="utf-8") as handle:
        json.dump(config, handle, indent=2, default=str)
    return target


def load_json_config(path, defaults: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Load a JSON configuration file and merge it over optional defaults."""
    with Path(path).open("r", encoding="utf-8") as handle:
        loaded = json.load(handle)
    if not isinstance(loaded, dict):
        raise ValueError(f"configuration file {path} must contain a JSON object")
    merged = dict(defaults or {})
    merged.update(loaded)
    return merged
