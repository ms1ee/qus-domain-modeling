"""Project-wide paths, default parameters and JSON configuration helpers.

Default parameter values follow the Product Requirements Document (PRD).
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Mapping

BASE_DIR: Path = Path(__file__).resolve().parent.parent
RAW_DATA_DIR: Path = BASE_DIR / "data"
RAW_DATA_PATH: Path = RAW_DATA_DIR / "epidemic_data.xlsx"

OUTPUT_DIR: Path = BASE_DIR / "output"
IMAGES_DIR: Path = OUTPUT_DIR / "images"
FRAMES_DIR: Path = IMAGES_DIR / "spatial_spread_frames"
DATA_DIR: Path = OUTPUT_DIR / "data"
RESULTS_DIR: Path = OUTPUT_DIR / "results"
REPORTS_DIR: Path = OUTPUT_DIR / "reports"
CONFIG_DIR: Path = OUTPUT_DIR / "config"

HUBEI_POPULATION: float = 58_500_000.0
SEED: int = 42
FRAME_INTERVAL: int = 5

SI_PARAMS: dict[str, Any] = {
    "N": 10000,
    "beta": 0.01,
    "r": 10,
    "S0": 9999,
    "I0": 1,
    "days": 200,
    "dt": 1.0,
}

SIR_PARAMS: dict[str, Any] = {
    "N": 10000,
    "beta": 0.05,
    "gamma": 0.1,
    "S0": 9999,
    "I0": 1,
    "R0": 0,
    "days": 100,
    "dt": 1.0,
}

SEIR_PARAMS: dict[str, Any] = {
    "N": 10000,
    "beta": 0.03,
    "sigma": 0.1,
    "gamma": 0.1,
    "S0": 9999,
    "E0": 0,
    "I0": 1,
    "R0": 0,
    "days": 160,
    "dt": 1.0,
    "latent_infectivity": 0.0,
}

ISOLATION_PARAMS: dict[str, Any] = {
    "N": 10000,
    "beta": 0.03,
    "sigma": 0.1,
    "gamma": 0.1,
    "q": 1e-6,
    "deltaI": 0.13,
    "gammaI": 0.007,
    "lambda_val": 0.01,
    "deltaH": 0.02,
    "alpha": 0.1,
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

SPATIAL_PARAMS: dict[str, Any] = {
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
    "initial_infected": 5,
    "kernel_length": 1.0,
}

# Isolation strategy name -> (exposed isolation rate v1, infectious isolation rate v2)
ISOLATION_STRATEGIES: dict[str, tuple[float, float]] = {
    "no_isolation": (0.0, 0.0),
    "prd_isolation": (1.0 / 5.0, 1.0 / 3.0),
    "strong_isolation": (1.0, 1.0),
}


def ensure_output_dirs() -> None:
    """Create every output directory used by the program."""
    for directory in (IMAGES_DIR, FRAMES_DIR, DATA_DIR, RESULTS_DIR, REPORTS_DIR, CONFIG_DIR):
        directory.mkdir(parents=True, exist_ok=True)


def save_json_config(path: Path | str, config: Mapping[str, Any]) -> Path:
    """Write a configuration mapping to a JSON file and return its path."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    try:
        with target.open("w", encoding="utf-8") as handle:
            json.dump(config, handle, indent=2, default=str, ensure_ascii=False)
    except OSError as exc:
        raise ValueError(f"cannot write configuration file {target}: {exc}") from exc
    return target


def load_json_config(path: Path | str) -> dict[str, Any]:
    """Read a JSON configuration file and return it as a dictionary."""
    source = Path(path)
    try:
        with source.open("r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"cannot read configuration file {source}: {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError(f"configuration file {source} must contain a JSON object")
    return data
