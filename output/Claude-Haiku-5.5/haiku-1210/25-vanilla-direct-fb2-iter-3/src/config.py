"""Project paths, default model parameters and JSON configuration handling."""
import copy
import json
import logging
from pathlib import Path

logger = logging.getLogger(__name__)

SRC_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = SRC_DIR.parent
DATA_DIR = PROJECT_ROOT / "data"
RAW_DATA_FILE = DATA_DIR / "epidemic_data.xlsx"
CONFIG_DIR = PROJECT_ROOT / "config"
CONFIG_FILE = CONFIG_DIR / "model_config.json"
OUTPUT_DIR = PROJECT_ROOT / "output"
IMAGES_DIR = OUTPUT_DIR / "images"
FRAMES_DIR = IMAGES_DIR / "spatial_spread_frames"
DATA_OUT_DIR = OUTPUT_DIR / "data"
RESULTS_DIR = OUTPUT_DIR / "results"
REPORTS_DIR = OUTPUT_DIR / "reports"

DEFAULT_CONFIG = {
    "random_seed": 42,
    "si": {"N": 10000, "beta": 0.01, "r": 10, "S0": 9999, "I0": 1,
           "days": 200, "dt": 1.0},
    "sir": {"N": 10000, "beta": 0.05, "gamma": 0.1, "S0": None, "I0": 1,
            "R0": 0, "days": 100, "dt": 1.0},
    "seir": {"N": 10000, "beta": 0.03, "sigma": 0.1, "gamma": 0.1, "r": 20,
             "S0": None, "E0": 0, "I0": 1, "R0": 0, "days": 160, "dt": 1.0,
             "latent_infectivity": 0.0},
    "isolation": {"N": 1000000, "beta": 0.3, "sigma": 0.2, "gamma": 0.1,
                  "q": 1e-6, "deltaI": 0.13, "gammaI": 0.007,
                  "lambda_val": 0.05, "deltaH": 0.1, "alpha": 0.1,
                  "S0": None, "E0": 50, "I0": 100, "Sq0": 0, "Eq0": 0,
                  "H0": 0, "R0": 0, "days": 70, "dt": 1.0},
    "spatial": {"grid_size": 50, "num_individuals": 2500, "sigma": 2.0,
                "beta": 0.04, "sigma_rate": 0.1, "gamma": 0.1,
                "v1": 0.2, "v2": 1.0 / 3.0, "isolation_duration": 14,
                "days": 160, "dt": 1.0, "initial_infected": 10,
                "transmission_distance": 4.0, "latent_infectivity": 0.5,
                "seed": 42, "frame_interval": 2},
    "data": {"population": 58500000, "sigma": 0.2, "expected_rows": 77},
    "sensitivity": {"factors": [0.8, 1.2]},
}


def save_config(config, path=CONFIG_FILE):
    """Write a configuration dictionary to a JSON file."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as fh:
        json.dump(config, fh, indent=2)


def load_config(path=CONFIG_FILE):
    """Load the JSON configuration, merging it over the defaults.

    If the file does not exist it is created with the default values.
    Unreadable files fall back to the defaults with an error log.
    """
    cfg = copy.deepcopy(DEFAULT_CONFIG)
    path = Path(path)
    if not path.is_file():
        save_config(cfg, path)
        return cfg
    try:
        with path.open("r", encoding="utf-8") as fh:
            user = json.load(fh)
    except (OSError, json.JSONDecodeError) as exc:
        logger.error("Cannot read configuration %s (%s); using defaults", path, exc)
        return cfg
    for key, value in user.items():
        if isinstance(value, dict) and isinstance(cfg.get(key), dict):
            cfg[key].update(value)
        else:
            cfg[key] = value
    return cfg


def ensure_output_dirs():
    """Create the output directory tree described in the PRD."""
    for directory in (IMAGES_DIR, FRAMES_DIR, DATA_OUT_DIR, RESULTS_DIR,
                      REPORTS_DIR, CONFIG_DIR, DATA_DIR):
        directory.mkdir(parents=True, exist_ok=True)
