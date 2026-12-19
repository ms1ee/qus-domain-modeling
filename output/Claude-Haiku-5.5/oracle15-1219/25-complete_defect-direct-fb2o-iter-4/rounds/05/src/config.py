"""Project paths, default model parameters and JSON configuration I/O."""

import copy
import json
from pathlib import Path

SRC_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = SRC_DIR.parent
DATA_DIR = PROJECT_ROOT / "data"
OUTPUT_DIR = PROJECT_ROOT / "output"
IMAGE_DIR = OUTPUT_DIR / "images"
FRAME_DIR = IMAGE_DIR / "spatial_spread_frames"
PROCESSED_DIR = OUTPUT_DIR / "data"
RESULT_DIR = OUTPUT_DIR / "results"
REPORT_DIR = OUTPUT_DIR / "reports"
RAW_DATA_FILE = DATA_DIR / "epidemic_data.xlsx"

DEFAULT_CONFIG = {
    "random_seed": 42,
    "si": {
        "N": 10000, "beta": 0.01, "r": 10, "S0": 9999, "I0": 1,
        "days": 200, "dt": 1.0,
    },
    "sir": {
        "N": 10000, "beta": 0.05, "gamma": 0.1, "I0": 1, "R0": 0,
        "days": 100, "dt": 1.0,
    },
    "seir": {
        "N": 10000, "beta": 0.03, "sigma": 0.1, "gamma": 0.1, "E0": 0,
        "I0": 1, "R0": 0, "days": 160, "dt": 1.0,
        "latent_infectiousness": 0.0,
    },
    "isolation": {
        "N": 1000000, "beta": 0.4, "sigma": 0.2, "gamma": 0.1,
        "q": 1e-6, "deltaI": 0.13, "gammaI": 0.007, "lambda_val": 0.05,
        "deltaH": 0.02, "alpha": 0.05, "E0": 20, "I0": 10, "Sq0": 0,
        "Eq0": 0, "H0": 0, "R0": 0, "days": 70, "dt": 1.0,
    },
    "spatial": {
        "grid_size": 50, "num_individuals": 2500, "sigma": 2.0,
        "beta": 0.04, "sigma_rate": 0.2, "gamma": 0.1, "v1": 0.2,
        "v2": 1.0 / 3.0, "isolation_duration": 14, "days": 100,
        "dt": 1.0, "initial_infected": 10, "kernel_scale": 1.0,
        "isolation_enabled": True, "seed": 42,
    },
    "data": {"population": 58500000, "latent_days": 5},
    "evaluation": {
        "sensitivity_factors": [0.8, 0.9, 1.1, 1.2],
        "high_beta": 0.3,
    },
}


def load_config(path=None):
    """Return the configuration, optionally overriding defaults from JSON.

    Sections present in the JSON file are merged key-by-key into the
    defaults. Raises ValueError for malformed files.
    """
    cfg = copy.deepcopy(DEFAULT_CONFIG)
    if path is None:
        return cfg
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except json.JSONDecodeError as exc:
        raise ValueError(f"invalid JSON in {path}: {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError("configuration file must contain a JSON object")
    for key, value in data.items():
        if isinstance(value, dict) and isinstance(cfg.get(key), dict):
            cfg[key].update(value)
        else:
            cfg[key] = value
    return cfg


def save_config(cfg, path):
    """Write the configuration dictionary as formatted JSON."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(cfg, handle, indent=2, ensure_ascii=False)


def ensure_output_dirs():
    """Create every output directory listed in the PRD structure."""
    for folder in (IMAGE_DIR, FRAME_DIR, PROCESSED_DIR, RESULT_DIR,
                   REPORT_DIR, DATA_DIR):
        folder.mkdir(parents=True, exist_ok=True)
