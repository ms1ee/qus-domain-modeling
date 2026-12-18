"""Project paths and default configuration shared by all modules.

All model parameters used by the program are collected in DEFAULT_CONFIG so
that they can be exported to, and overridden from, a JSON configuration file.
"""

import copy
import json
import logging
from pathlib import Path

logger = logging.getLogger(__name__)

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"
RAW_DATA_FILE = DATA_DIR / "epidemic_data.xlsx"
OUTPUT_DIR = PROJECT_ROOT / "output"
IMAGES_DIR = OUTPUT_DIR / "images"
FRAMES_DIR = IMAGES_DIR / "spatial_spread_frames"
PROCESSED_DIR = OUTPUT_DIR / "data"
RESULTS_DIR = OUTPUT_DIR / "results"
REPORTS_DIR = OUTPUT_DIR / "reports"
CONFIG_DIR = PROJECT_ROOT / "config"
CONFIG_FILE = CONFIG_DIR / "model_parameters.json"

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
        "N": 10000, "beta": 0.03, "sigma": 0.1, "gamma": 0.1, "r": 20,
        "S0": 9999, "E0": 0, "I0": 1, "R0": 0, "days": 160, "dt": 1.0,
        "latent_infectiousness": 0.0,
    },
    "isolation_seir": {
        "N": 10000, "beta": 0.03, "sigma": 0.1, "gamma": 0.1,
        "q": 0.000001, "deltaI": 0.13, "gammaI": 0.007,
        "lambda_val": 0.05, "deltaH": 0.0, "alpha": 0.05,
        "S0": 9990, "E0": 0, "I0": 10, "Sq0": 0, "Eq0": 0, "H0": 0,
        "R0": 0, "days": 70, "dt": 1.0,
    },
    "spatial": {
        "grid_size": 50, "num_individuals": 2500, "sigma": 2.0,
        "beta": 0.04, "sigma_rate": 0.1, "gamma": 0.1,
        "v1": 0.2, "v2": 0.3333333333333333, "isolation_duration": 14,
        "days": 100, "dt": 1.0, "initial_infected": 10,
        "distance_threshold": 4.0, "seed": 42,
    },
    "data": {
        "population": 58500000, "latent_window": 5, "holdout_days": 14,
    },
    "estimation": {
        "algorithms": ["least_squares", "nelder-mead"],
        "max_iterations": 500,
        "tolerance": 1e-8,
    },
    "sensitivity": {
        "parameters": ["beta", "sigma", "gamma", "r"],
        "variations": [-0.2, -0.1, 0.1, 0.2],
    },
    "latent_comparison": {"latent_infectiousness": 0.5},
    "experiments": {"isolation_runs": 3, "frame_interval": 5},
}


def ensure_output_dirs():
    """Create every output and data directory used by the program."""
    for directory in (DATA_DIR, IMAGES_DIR, FRAMES_DIR, PROCESSED_DIR,
                      RESULTS_DIR, REPORTS_DIR, CONFIG_DIR):
        directory.mkdir(parents=True, exist_ok=True)


def load_config(path=None):
    """Return the configuration dictionary.

    Values from the JSON file (if any) override the defaults section by
    section. An explicitly requested file that does not exist raises
    FileNotFoundError; a malformed file raises ValueError.
    """
    config = copy.deepcopy(DEFAULT_CONFIG)
    target = Path(path) if path else CONFIG_FILE
    if not target.exists():
        if path:
            raise FileNotFoundError(f"configuration file not found: {target}")
        logger.info("no configuration file found, using built-in defaults")
        return config
    try:
        with open(target, encoding="utf-8") as handle:
            user_config = json.load(handle)
    except json.JSONDecodeError as exc:
        raise ValueError(f"malformed configuration file {target}: {exc}") from exc
    if not isinstance(user_config, dict):
        raise ValueError(f"configuration file {target} must contain a JSON object")
    for section, values in user_config.items():
        if isinstance(values, dict) and isinstance(config.get(section), dict):
            config[section].update(values)
        else:
            config[section] = values
    logger.info("loaded configuration from %s", target)
    return config


def save_default_config(path=None):
    """Write the default configuration to a JSON file and return its path."""
    target = Path(path) if path else CONFIG_FILE
    target.parent.mkdir(parents=True, exist_ok=True)
    with open(target, "w", encoding="utf-8") as handle:
        json.dump(DEFAULT_CONFIG, handle, indent=2, ensure_ascii=False)
    return str(target)
