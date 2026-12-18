"""Project configuration: paths, PRD default parameters and JSON helpers.

All default values come from the Product Requirements Document (PRD).
"""
from __future__ import annotations

import copy
import json
import logging
from pathlib import Path

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------
PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"
EPIDEMIC_DATA_FILE = DATA_DIR / "epidemic_data.xlsx"
CONFIG_DIR = PROJECT_ROOT / "config"
MODEL_CONFIG_FILE = CONFIG_DIR / "model_config.json"

OUTPUT_DIR = PROJECT_ROOT / "output"
IMAGES_DIR = OUTPUT_DIR / "images"
SPATIAL_FRAMES_DIR = IMAGES_DIR / "spatial_spread_frames"
DATA_OUT_DIR = OUTPUT_DIR / "data"
RESULTS_DIR = OUTPUT_DIR / "results"
REPORTS_DIR = OUTPUT_DIR / "reports"

# ---------------------------------------------------------------------------
# Global constants
# ---------------------------------------------------------------------------
RANDOM_SEED = 42
# Assumed population of Hubei Province used to convert case counts to S/E/I/R.
HUBEI_POPULATION = 58_500_000
# Length of the window (days) used to estimate the unconfirmed exposed pool.
INCUBATION_WINDOW_DAYS = 5

# ---------------------------------------------------------------------------
# PRD default parameters
# ---------------------------------------------------------------------------
SI_DEFAULTS = {
    "N": 10000, "beta": 0.01, "r": 10.0, "S0": 9999, "I0": 1, "days": 200, "dt": 1.0,
}

SIR_DEFAULTS = {
    "N": 10000, "beta": 0.05, "gamma": 0.1, "S0": 9999, "I0": 1, "R0": 0,
    "days": 100, "dt": 1.0,
}

# S0 = None means "S0 = N - E0 - I0 - R0" (PRD: S0 = N - 1 with E0=0, I0=1, R0=0).
SEIR_DEFAULTS = {
    "N": 10000, "beta": 0.03, "sigma": 0.1, "gamma": 0.1, "r": 20.0,
    "S0": None, "E0": 0, "I0": 1, "R0": 0, "days": 160, "dt": 0.1,
    "latent_infectiousness": 0.0,
}

ISOLATION_SEIR_DEFAULTS = {
    "N": 10000, "beta": 0.3, "sigma": 0.2, "gamma": 0.1, "q": 1e-6,
    "deltaI": 0.13, "gammaI": 0.007, "lambda_val": 0.05, "deltaH": 0.02,
    "alpha": 0.01, "S0": 9990, "E0": 5, "I0": 5, "Sq0": 0, "Eq0": 0, "H0": 0,
    "R0": 0, "days": 70, "dt": 0.1,
}

SPATIAL_DEFAULTS = {
    "grid_size": 50,
    "num_individuals": 2500,
    "sigma": 2.0,
    "beta": 0.04,
    "sigma_rate": 0.2,       # E -> I rate (per day)
    "gamma": 0.1,            # I -> R rate (per day)
    "v1": 1.0 / 5.0,         # exposed isolation rate (per day)
    "v2": 1.0 / 3.0,         # infectious isolation rate (per day)
    "isolation_duration": 14,
    "days": 100,
    "dt": 1.0,
    "initial_infected": 10,
    "distance_threshold": 4.0,
    "seed": RANDOM_SEED,
}


def all_default_configs() -> dict:
    """Return a fresh deep copy of every default configuration."""
    return {
        "SI": copy.deepcopy(SI_DEFAULTS),
        "SIR": copy.deepcopy(SIR_DEFAULTS),
        "SEIR": copy.deepcopy(SEIR_DEFAULTS),
        "ISOLATION_SEIR": copy.deepcopy(ISOLATION_SEIR_DEFAULTS),
        "SPATIAL": copy.deepcopy(SPATIAL_DEFAULTS),
    }


def ensure_output_dirs() -> None:
    """Create every input/output directory used by the program."""
    for directory in (DATA_DIR, CONFIG_DIR, IMAGES_DIR, SPATIAL_FRAMES_DIR,
                      DATA_OUT_DIR, RESULTS_DIR, REPORTS_DIR):
        directory.mkdir(parents=True, exist_ok=True)


def save_config_json(path, configs: dict) -> bool:
    """Write configuration dictionaries to a JSON file. Returns False on failure."""
    try:
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(configs, handle, indent=2, ensure_ascii=False)
        return True
    except (OSError, TypeError, ValueError) as exc:
        logger.error("could not save configuration to %s: %s", path, exc)
        return False


def load_config_json(path=MODEL_CONFIG_FILE) -> dict:
    """Load configuration from JSON, merged over the defaults.

    Missing or unreadable files fall back to the PRD defaults.
    """
    merged = all_default_configs()
    path = Path(path)
    if not path.exists():
        logger.info("configuration file %s not found; using PRD defaults", path)
        return merged
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        logger.error("could not read configuration %s: %s; using defaults", path, exc)
        return merged
    if not isinstance(data, dict):
        logger.error("configuration %s must contain a JSON object; using defaults", path)
        return merged
    for key in merged:
        if isinstance(data.get(key), dict):
            merged[key].update(data[key])
    return merged
