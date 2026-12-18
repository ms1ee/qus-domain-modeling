"""Project paths, default model parameters and JSON configuration helpers."""

from __future__ import annotations

import copy
import json
import logging
from pathlib import Path
from typing import Any, Dict, Optional

logger = logging.getLogger(__name__)

SRC_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = SRC_DIR.parent
DATA_DIR = PROJECT_ROOT / "data"
RAW_DATA_FILE = DATA_DIR / "epidemic_data.xlsx"
OUTPUT_DIR = PROJECT_ROOT / "output"
IMAGE_DIR = OUTPUT_DIR / "images"
FRAME_DIR = IMAGE_DIR / "spatial_spread_frames"
PROCESSED_DIR = OUTPUT_DIR / "data"
RESULTS_DIR = OUTPUT_DIR / "results"
REPORT_DIR = OUTPUT_DIR / "reports"
MODEL_CONFIG_FILE = OUTPUT_DIR / "model_config.json"

DEFAULT_PARAMS: Dict[str, Any] = {
    "si": {"N": 10000, "beta": 0.01, "r": 10, "S0": 9999, "I0": 1,
           "days": 200, "dt": 1.0},
    "sir": {"N": 10000, "beta": 0.05, "gamma": 0.1, "S0": 9999, "I0": 1,
            "R0": 0, "days": 100, "dt": 1.0},
    "seir": {"N": 10000, "beta": 0.03, "sigma": 0.1, "gamma": 0.1, "r": 20,
             "S0": 9999, "E0": 0, "I0": 1, "R0": 0, "days": 160, "dt": 1.0,
             "latent_infectiousness": 0.0},
    "isolation": {"N": 58500000, "beta": 0.3, "sigma": 0.2, "gamma": 0.1,
                  "q": 0.000001, "deltaI": 0.13, "gammaI": 0.007,
                  "lambda_val": 0.01, "deltaH": 0.02, "alpha": 0.05,
                  "S0": None, "E0": 10, "I0": 10, "Sq0": 0, "Eq0": 0,
                  "H0": 0, "R0": 0, "days": 70, "dt": 1.0},
    "spatial": {"grid_size": 50, "num_individuals": 2500, "sigma": 2.0,
                "beta": 0.04, "sigma_rate": 0.2, "gamma": 0.1, "v1": 0.2,
                "v2": 1.0 / 3.0, "isolation_duration": 14, "days": 100,
                "dt": 1.0, "initial_infected": 5,
                "transmission_distance": 4.0, "seed": 2024},
    "hubei_population": 58500000,
    "incubation_days": 5,
    "sensitivity_factors": [0.8, 0.9, 1.0, 1.1, 1.2],
}


def ensure_output_dirs() -> None:
    """Create every output directory used by the program."""
    for folder in (OUTPUT_DIR, IMAGE_DIR, FRAME_DIR, PROCESSED_DIR,
                   RESULTS_DIR, REPORT_DIR, DATA_DIR):
        folder.mkdir(parents=True, exist_ok=True)


def save_json(data: Any, path: Path) -> None:
    """Write ``data`` as pretty-printed JSON, creating parent folders."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        with path.open("w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2, ensure_ascii=False)
    except (OSError, TypeError, ValueError) as exc:
        logger.error("Could not save JSON to %s: %s", path, exc)
        raise


def load_json(path: Path) -> Optional[Dict[str, Any]]:
    """Read a JSON file; return ``None`` when it is missing or invalid."""
    path = Path(path)
    if not path.exists():
        return None
    try:
        with path.open("r", encoding="utf-8") as handle:
            data = json.load(handle)
        if not isinstance(data, dict):
            logger.warning("JSON config %s must contain an object", path)
            return None
        return data
    except (OSError, json.JSONDecodeError) as exc:
        logger.warning("Could not read JSON config %s: %s", path, exc)
        return None


def load_model_config(path: Optional[Path] = None) -> Dict[str, Any]:
    """Return the parameter dictionary, optionally overriding sections from JSON.

    Sections present in the JSON file replace the matching default section
    key by key; unknown sections are kept as given.
    """
    params = copy.deepcopy(DEFAULT_PARAMS)
    if path is None:
        return params
    overrides = load_json(Path(path))
    if overrides is None:
        return params
    for section, values in overrides.items():
        if isinstance(values, dict) and isinstance(params.get(section), dict):
            params[section].update(values)
        else:
            params[section] = values
    return params
