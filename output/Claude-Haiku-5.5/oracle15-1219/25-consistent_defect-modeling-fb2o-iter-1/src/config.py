"""Project paths, PRD parameter sets and small file helpers.

Paths are resolved relative to the project root (the directory that contains
``src/``) so that the program can be started from any working directory.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict

ROOT_DIR: Path = Path(__file__).resolve().parent.parent
DATA_DIR: Path = ROOT_DIR / "data"
OUTPUT_DIR: Path = ROOT_DIR / "output"
IMAGES_DIR: Path = OUTPUT_DIR / "images"
SPATIAL_FRAMES_DIR: Path = IMAGES_DIR / "spatial_spread_frames"
PROCESSED_DATA_DIR: Path = OUTPUT_DIR / "data"
RESULTS_DIR: Path = OUTPUT_DIR / "results"
REPORTS_DIR: Path = OUTPUT_DIR / "reports"
EPIDEMIC_DATA_FILE: Path = DATA_DIR / "epidemic_data.xlsx"

# Total population of Hubei Province (assumption used to derive S = N - C).
HUBEI_POPULATION: int = 58_500_000
EXPECTED_DATA_ROWS: int = 77
EXPECTED_DATA_COLUMNS: int = 10

# ---------------------------------------------------------------------------
# Parameter sets taken from the PRD (the models hold identical defaults).
# ---------------------------------------------------------------------------
SI_CONFIG: Dict[str, Any] = {
    "N": 10000,
    "beta": 0.01,
    "r": 10,
    "S0": 9999,
    "I0": 1,
    "days": 200,
    "dt": 1.0,
}

SIR_CONFIG: Dict[str, Any] = {
    "N": 10000,
    "beta": 0.05,
    "gamma": 0.1,
    "S0": 9999,
    "I0": 1,
    "R0": 0,
    "days": 100,
    "dt": 1.0,
}

SEIR_CONFIG: Dict[str, Any] = {
    "N": 10000,
    "beta": 0.03,
    "sigma": 0.1,
    "gamma": 0.1,
    "r": 20,
    "S0": 9999,
    "E0": 0,
    "I0": 1,
    "R0": 0,
    "days": 160,
    "dt": 1.0,
}

# Assumed values for the parameters the PRD does not quantify.
ISOLATION_SEIR_CONFIG: Dict[str, Any] = {
    "N": 58_500_000,
    "beta": 0.3,
    "sigma": 0.2,
    "gamma": 0.02,
    "q": 1e-6,
    "deltaI": 0.13,
    "gammaI": 0.007,
    "lambda_val": 0.01,
    "deltaH": 0.05,
    "alpha": 0.1,
    "S0": None,  # None -> N - E0 - I0 - Sq0 - Eq0 - H0 - R0
    "E0": 100,
    "I0": 50,
    "Sq0": 0,
    "Eq0": 0,
    "H0": 0,
    "R0": 0,
    "days": 70,
    "dt": 0.1,
}

SPATIAL_CONFIG: Dict[str, Any] = {
    "grid_size": 50,
    "num_individuals": 2500,
    "sigma": 2.0,
    "beta": 0.04,
    "transmission_distance_threshold": 4.0,
    "sigma_rate": 0.1,
    "gamma": 0.1,
    "v1": 1.0 / 5.0,
    "v2": 1.0 / 3.0,
    "isolation_duration": 14,
    "days": 160,
    "dt": 1.0,
    "initial_infected": 10,
    "seed": 42,
}


def ensure_output_dirs() -> None:
    """Create every output directory used by the program."""
    for directory in (
        IMAGES_DIR,
        SPATIAL_FRAMES_DIR,
        PROCESSED_DATA_DIR,
        RESULTS_DIR,
        REPORTS_DIR,
    ):
        directory.mkdir(parents=True, exist_ok=True)


def save_json(data: Any, path: Path | str) -> Path:
    """Write ``data`` as pretty-printed UTF-8 JSON and return the path."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2, default=str, ensure_ascii=False)
    return target
