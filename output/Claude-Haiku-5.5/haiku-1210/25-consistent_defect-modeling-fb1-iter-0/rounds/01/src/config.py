"""Project-wide paths, default model parameters and JSON configuration helpers."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_FILE = PROJECT_ROOT / "data" / "epidemic_data.xlsx"
HUBEI_POPULATION = 58_500_000

# Default parameter sets (PRD values). Exported to config/model_parameters.json.
DEFAULT_PARAMETERS: Dict[str, Dict[str, Any]] = {
    "si": {
        "N": 10000, "beta": 0.01, "r": 10, "S0": 9999, "I0": 1, "days": 200, "dt": 0.1,
    },
    "sir": {
        "N": 10000, "beta": 0.05, "gamma": 0.1, "I0": 1, "R0": 0, "days": 100, "dt": 0.1,
    },
    "seir": {
        "N": 10000, "beta": 0.03, "sigma": 0.1, "gamma": 0.1, "r": 20,
        "E0": 0, "I0": 1, "R0": 0, "days": 160, "dt": 0.1,
    },
    "isolation_seir": {
        "N": 10000, "beta": 0.6, "sigma": 0.2, "gamma": 0.1, "q": 0.000001,
        "deltaI": 0.13, "gammaI": 0.007, "lambda_val": 0.05, "deltaH": 0.02,
        "alpha": 0.0, "E0": 0, "I0": 1, "Sq0": 0, "Eq0": 0, "H0": 0, "R0": 0,
        "days": 70, "dt": 0.1,
    },
    "spatial": {
        "grid_size": 50.0, "num_individuals": 2500, "sigma": 2.0, "beta": 0.04,
        "sigma_rate": 0.1, "gamma": 0.1, "v1": 1.0 / 5.0, "v2": 1.0 / 3.0,
        "isolation_duration": 14, "days": 100, "dt": 1.0, "initial_infected": 10,
        "transmission_distance_threshold": 4.0, "seed": None,
    },
}


def load_json(path: Path | str) -> Dict[str, Any]:
    """Load a JSON configuration file and return its content as a dictionary."""
    with open(path, "r", encoding="utf-8") as handle:
        return json.load(handle)


def save_json(data: Dict[str, Any], path: Path | str) -> Path:
    """Write a dictionary to a JSON file, creating parent directories if needed."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    with open(target, "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2, ensure_ascii=False)
    return target


def ensure_output_dirs(root: Path | str = PROJECT_ROOT) -> Dict[str, Path]:
    """Create the output directory tree described in the PRD and return its paths."""
    base = Path(root) / "output"
    dirs = {
        "output": base,
        "images": base / "images",
        "spatial_frames": base / "images" / "spatial_spread_frames",
        "data": base / "data",
        "results": base / "results",
        "reports": base / "reports",
        "config": Path(root) / "config",
    }
    for path in dirs.values():
        path.mkdir(parents=True, exist_ok=True)
    return dirs
