"""Project paths and default configurations taken from the PRD.

All output directories follow the output structure given in PRD section 5.5.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Optional

import numpy as np

SRC_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = SRC_DIR.parent
DATA_DIR = PROJECT_ROOT / "data"
EPIDEMIC_DATA_FILE = DATA_DIR / "epidemic_data.xlsx"
OUTPUT_DIR = PROJECT_ROOT / "output"
IMAGES_DIR = OUTPUT_DIR / "images"
SPATIAL_FRAMES_DIR = IMAGES_DIR / "spatial_spread_frames"
PROCESSED_DATA_DIR = OUTPUT_DIR / "data"
RESULTS_DIR = OUTPUT_DIR / "results"
REPORTS_DIR = OUTPUT_DIR / "reports"
CONFIG_DIR = PROJECT_ROOT / "config"

RANDOM_SEED = 2024
HUBEI_POPULATION = 58_500_000
LATENT_DAYS = 5          # look-ahead (days) used to estimate exposed counts from data
SPATIAL_FRAME_INTERVAL = 5
SPATIAL_REPLICATES = 3

SI_CONFIG = {
    "N": 10000, "beta": 0.01, "r": 10, "S0": 9999, "I0": 1, "days": 200, "dt": 1.0,
}
SIR_CONFIG = {
    "N": 10000, "beta": 0.05, "gamma": 0.1, "S0": 9999, "I0": 1, "R0": 0,
    "days": 100, "dt": 0.1,
}
SEIR_CONFIG = {
    "N": 10000, "beta": 0.03, "sigma": 0.1, "gamma": 0.1, "r": 20,
    "S0": 9999, "E0": 0, "I0": 1, "R0": 0, "days": 160, "dt": 0.1,
    "E_infectivity": 0.0,
}
ISOLATION_CONFIG = {
    "N": 58_500_000, "beta": 0.6, "sigma": 0.2, "gamma": 0.1, "q": 0.000001,
    "deltaI": 0.13, "gammaI": 0.007, "lambda_val": 0.05, "deltaH": 0.1,
    "alpha": 0.001, "S0": 58_499_700, "E0": 200, "I0": 100, "Sq0": 0,
    "Eq0": 0, "H0": 0, "R0": 0, "days": 70, "dt": 0.1,
}
SPATIAL_CONFIG = {
    "grid_size": 50, "num_individuals": 2500, "sigma": 2.0, "beta": 0.04,
    "sigma_rate": 0.2, "gamma": 0.1, "v1": 1 / 5, "v2": 1 / 3,
    "isolation_duration": 14, "days": 100, "dt": 1.0, "initial_infected": 20,
    "transmission_distance": 4,
}
SPATIAL_STRATEGIES = {
    "no_isolation": {"v1": 0.0, "v2": 0.0},
    "default_isolation": {"v1": 1 / 5, "v2": 1 / 3},
    "strict_isolation": {"v1": 0.5, "v2": 0.5},
}


def ensure_output_dirs() -> None:
    """Create every output and configuration directory if it does not exist."""
    for folder in (IMAGES_DIR, SPATIAL_FRAMES_DIR, PROCESSED_DATA_DIR,
                   RESULTS_DIR, REPORTS_DIR, CONFIG_DIR):
        folder.mkdir(parents=True, exist_ok=True)


def _json_default(obj):
    """Convert numpy and path objects into JSON-serialisable values."""
    if isinstance(obj, np.generic):
        return obj.item()
    if isinstance(obj, Path):
        return str(obj)
    raise TypeError(f"Object of type {type(obj).__name__} is not JSON serialisable")


def save_config_json(path: Optional[Path] = None) -> Path:
    """Write all model configurations to a JSON file and return its path."""
    target = Path(path) if path is not None else CONFIG_DIR / "model_config.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "random_seed": RANDOM_SEED,
        "hubei_population": HUBEI_POPULATION,
        "latent_days": LATENT_DAYS,
        "models": {
            "SI": SI_CONFIG,
            "SIR": SIR_CONFIG,
            "SEIR": SEIR_CONFIG,
            "isolation_SEIR": ISOLATION_CONFIG,
            "spatial_brownian": SPATIAL_CONFIG,
            "spatial_strategies": SPATIAL_STRATEGIES,
        },
    }
    with open(target, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, indent=2, ensure_ascii=False, default=_json_default)
    return target
