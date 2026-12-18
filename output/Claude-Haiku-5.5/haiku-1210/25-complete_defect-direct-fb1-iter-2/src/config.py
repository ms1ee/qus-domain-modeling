"""Project paths, default model parameters and JSON configuration handling."""

import copy
import json
import logging
from pathlib import Path

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Paths (all relative to the project root, i.e. the parent of src/)
# ---------------------------------------------------------------------------
PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"
RAW_DATA_FILE = DATA_DIR / "epidemic_data.xlsx"
CONFIG_DIR = PROJECT_ROOT / "config"
CONFIG_FILE = CONFIG_DIR / "model_config.json"
OUTPUT_DIR = PROJECT_ROOT / "output"
IMAGE_DIR = OUTPUT_DIR / "images"
FRAME_DIR = IMAGE_DIR / "spatial_spread_frames"
PROCESSED_DIR = OUTPUT_DIR / "data"
RESULT_DIR = OUTPUT_DIR / "results"
REPORT_DIR = OUTPUT_DIR / "reports"

# ---------------------------------------------------------------------------
# Default parameters (JSON serialisable)
# ---------------------------------------------------------------------------
DEFAULT_CONFIG = {
    "si": {
        "N": 10000, "beta": 0.01, "r": 10, "S0": 9999, "I0": 1,
        "days": 200, "dt": 0.1,
    },
    "sir": {
        "N": 10000, "beta": 0.05, "gamma": 0.1, "S0": 9999, "I0": 1,
        "R0": 0, "days": 100, "dt": 0.1,
    },
    "seir": {
        "N": 10000, "beta": 0.03, "sigma": 0.1, "gamma": 0.1,
        "E0": 0, "I0": 1, "R0": 0, "days": 160, "dt": 0.1,
    },
    "isolation": {
        "N": 10000, "beta": 0.03, "sigma": 0.1, "gamma": 0.1,
        "q": 0.000001, "deltaI": 0.13, "gammaI": 0.007,
        "lambda_val": 0.02, "deltaH": 0.05, "alpha": 0.2,
        "S0": 9990, "E0": 0, "I0": 10, "Sq0": 0, "Eq0": 0, "H0": 0,
        "R0": 0, "days": 70, "dt": 0.1,
    },
    "spatial": {
        "grid_size": 50, "num_individuals": 2500, "sigma": 2.0,
        "beta": 0.04, "sigma_rate": 0.1, "gamma": 0.1,
        "v1": 0.2, "v2": 0.3333333333, "isolation_duration": 14,
        "days": 100, "dt": 1.0, "initial_infected": 10,
        "contact_radius": 3.0, "frame_interval": 1, "random_seed": 42,
    },
    "population": 58500000,
    "latent_days": 5,
    "estimation_holdout_fraction": 0.8,
    "sensitivity_levels": [0.8, 0.9, 1.0, 1.1, 1.2],
    "sensitivity_change": 0.2,
    "random_seed": 42,
}


def ensure_output_dirs():
    """Create every directory used for inputs, outputs and configuration."""
    for directory in (DATA_DIR, CONFIG_DIR, IMAGE_DIR, FRAME_DIR,
                      PROCESSED_DIR, RESULT_DIR, REPORT_DIR):
        directory.mkdir(parents=True, exist_ok=True)


def default_config():
    """Return a deep copy of the default configuration."""
    return copy.deepcopy(DEFAULT_CONFIG)


def merge_config(user_config):
    """Merge a user configuration (one level of sections) over the defaults."""
    merged = default_config()
    for key, value in (user_config or {}).items():
        if isinstance(value, dict) and isinstance(merged.get(key), dict):
            merged[key].update(value)
        else:
            merged[key] = value
    return merged


def save_config(config, path=CONFIG_FILE):
    """Write a configuration dictionary to a JSON file."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(config, handle, indent=2, ensure_ascii=False)
    except OSError as exc:
        logger.error("could not write configuration %s: %s", path, exc)
        raise
    return path


def load_config(path=CONFIG_FILE):
    """Load the JSON configuration, creating it from defaults when missing.

    Malformed files fall back to the default configuration with a warning.
    """
    path = Path(path)
    if not path.exists():
        logger.info("configuration file %s not found, creating defaults", path)
        try:
            save_config(DEFAULT_CONFIG, path)
        except OSError:
            pass
        return default_config()
    try:
        with open(path, "r", encoding="utf-8") as handle:
            user = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        logger.warning("invalid configuration %s (%s); using defaults", path, exc)
        return default_config()
    if not isinstance(user, dict):
        logger.warning("configuration root must be an object; using defaults")
        return default_config()
    return merge_config(user)
