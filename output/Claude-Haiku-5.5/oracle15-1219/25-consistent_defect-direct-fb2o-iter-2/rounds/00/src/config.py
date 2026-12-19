"""Project paths and default run configurations used by the main entry point.

All model parameters follow the PRD. The dictionaries below are also dumped to
JSON (output/config.json) so that every run is reproducible and auditable.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------
PROJECT_ROOT: Path = Path(__file__).resolve().parents[1]
DATA_DIR: Path = PROJECT_ROOT / "data"
RAW_DATA_FILE: Path = DATA_DIR / "epidemic_data.xlsx"

OUTPUT_DIR: Path = PROJECT_ROOT / "output"
IMAGE_DIR: Path = OUTPUT_DIR / "images"
FRAME_DIR: Path = IMAGE_DIR / "spatial_spread_frames"
DATA_OUT_DIR: Path = OUTPUT_DIR / "data"
RESULT_DIR: Path = OUTPUT_DIR / "results"
REPORT_DIR: Path = OUTPUT_DIR / "reports"
CONFIG_FILE: Path = OUTPUT_DIR / "config.json"

# ---------------------------------------------------------------------------
# Real-data settings
# ---------------------------------------------------------------------------
HUBEI_POPULATION: int = 58_500_000   # approximate population of Hubei Province
INCUBATION_DAYS: int = 5             # lag used to derive the exposed compartment
TRAIN_FRACTION: float = 0.8          # share of observations used for fitting

# ---------------------------------------------------------------------------
# Model configurations (PRD values)
# ---------------------------------------------------------------------------
SI_CONFIG: Dict[str, Any] = {
    "N": 10000, "beta": 0.01, "r": 10, "S0": 9999, "I0": 1,
    "days": 200, "dt": 0.1,
}

SIR_CONFIG: Dict[str, Any] = {
    "N": 10000, "beta": 0.05, "gamma": 0.1, "S0": 9999, "I0": 1, "R0": 0,
    "days": 100, "dt": 0.1,
}

SEIR_CONFIG: Dict[str, Any] = {
    "N": 10000, "beta": 0.03, "sigma": 0.1, "gamma": 0.1, "r": 20,
    "S0": 9999, "E0": 0, "I0": 1, "R0": 0, "days": 160, "dt": 0.1,
    "latent_infectiousness": 0.0,
}

ISOLATION_CONFIG: Dict[str, Any] = {
    "N": 10000, "beta": 0.3, "sigma": 0.2, "gamma": 0.05, "q": 1e-6,
    "deltaI": 0.13, "gammaI": 0.007, "lambda_val": 0.01, "deltaH": 0.05,
    "alpha": 0.1, "S0": 9999, "E0": 0, "I0": 1, "Sq0": 0, "Eq0": 0,
    "H0": 0, "R0": 0, "days": 70, "dt": 0.1,
}

SPATIAL_CONFIG: Dict[str, Any] = {
    "grid_size": 50, "num_individuals": 2500, "sigma": 2.0, "beta": 0.04,
    "sigma_rate": 0.1, "gamma": 0.1, "v1": 1.0 / 5.0, "v2": 1.0 / 3.0,
    "isolation_duration": 14, "days": 100, "dt": 1.0, "initial_infected": 10,
    "distance_threshold": 4.0, "latent_infectiousness": 0.0,
    "isolation_enabled": True, "record_snapshots": True, "seed": 42,
}

FRAME_INTERVAL: int = 2  # save one spatial frame every N days


def ensure_output_dirs() -> None:
    """Create every output directory used by the program."""
    for directory in (OUTPUT_DIR, IMAGE_DIR, FRAME_DIR, DATA_OUT_DIR,
                      RESULT_DIR, REPORT_DIR, DATA_DIR):
        directory.mkdir(parents=True, exist_ok=True)


def save_json(path: Path, data: Dict[str, Any]) -> Path:
    """Write a dictionary to a UTF-8 JSON file and return the path."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2, ensure_ascii=False, default=str)
    return path
