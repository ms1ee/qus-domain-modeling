"""Project paths, default JSON-serialisable configuration and config helpers.

This module has no dependency on the model packages so it can be imported
from anywhere under src/.
"""

import copy
import json
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"
RAW_DATA_FILE = DATA_DIR / "epidemic_data.xlsx"
CONFIG_FILE = PROJECT_ROOT / "config" / "model_parameters.json"

OUTPUT_DIR = PROJECT_ROOT / "output"
IMAGES_DIR = OUTPUT_DIR / "images"
SPATIAL_FRAMES_DIR = IMAGES_DIR / "spatial_spread_frames"
PROCESSED_DATA_DIR = OUTPUT_DIR / "data"
RESULTS_DIR = OUTPUT_DIR / "results"
REPORTS_DIR = OUTPUT_DIR / "reports"

HUBEI_POPULATION = 58_500_000

DEFAULT_CONFIG = {
    "si": {
        "N": 10000, "beta": 0.01, "r": 10, "S0": 9999, "I0": 1,
        "days": 200, "dt": 1.0,
    },
    "sir": {
        "N": 10000, "beta": 0.05, "gamma": 0.1, "S0": 9999, "I0": 1,
        "R0": 0, "days": 100, "dt": 1.0,
    },
    "seir": {
        "N": 10000, "beta": 0.03, "sigma": 0.1, "gamma": 0.1, "S0": 9999,
        "E0": 0, "I0": 1, "R0": 0, "days": 160, "dt": 1.0,
        "latent_infectivity": 0.0,
    },
    "isolation_seir": {
        "N": 10000, "beta": 0.3, "sigma": 0.2, "gamma": 0.1, "q": 1e-6,
        "deltaI": 0.13, "gammaI": 0.007, "lambda_val": 0.02, "deltaH": 0.1,
        "alpha": 0.05, "S0": 9999, "E0": 0, "I0": 1, "Sq0": 0, "Eq0": 0,
        "H0": 0, "R0": 0, "days": 70, "dt": 1.0,
    },
    "spatial": {
        "grid_size": 50, "num_individuals": 2500, "sigma": 2.0, "beta": 0.04,
        "sigma_rate": 0.2, "gamma": 0.1, "v1": 0.2, "v2": 1.0 / 3.0,
        "isolation_duration": 14, "days": 100, "dt": 1.0,
        "initial_infected": 10, "kernel_scale": 2.0, "seed": 2024,
        "frame_interval": 5,
    },
    "data": {
        "population": HUBEI_POPULATION,
        "incubation_lag_days": 7,
        "estimation_method": "least_squares",
    },
}


def get_default_config():
    """Return a deep copy of the default configuration."""
    return copy.deepcopy(DEFAULT_CONFIG)


def load_config(path=CONFIG_FILE):
    """Load a JSON configuration file merged over the defaults.

    Raises ValueError when the file exists but cannot be parsed.
    """
    defaults = get_default_config()
    path = Path(path)
    if not path.exists():
        return defaults
    try:
        with open(path, "r", encoding="utf-8") as handle:
            user_cfg = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"cannot read configuration file {path}: {exc}") from exc
    if not isinstance(user_cfg, dict):
        raise ValueError("configuration file must contain a JSON object")
    for section, values in user_cfg.items():
        if isinstance(values, dict) and isinstance(defaults.get(section), dict):
            defaults[section].update(values)
        else:
            defaults[section] = values
    return defaults


def save_config(config, path=CONFIG_FILE):
    """Write the configuration as formatted JSON."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(config, handle, indent=2, ensure_ascii=False)


def ensure_output_directories():
    """Create all output directories used by the program."""
    for directory in (IMAGES_DIR, SPATIAL_FRAMES_DIR, PROCESSED_DATA_DIR,
                      RESULTS_DIR, REPORTS_DIR):
        directory.mkdir(parents=True, exist_ok=True)
