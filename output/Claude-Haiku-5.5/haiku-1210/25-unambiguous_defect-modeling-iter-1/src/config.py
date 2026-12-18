"""Central configuration for the project.

Holds filesystem locations, the default parameter set of every model (taken
from the PRD where the PRD specifies a value, otherwise a documented choice)
and the settings of the analysis pipeline.  Defaults can be overridden through
the JSON file ``config/model_config.json`` which is created on first use.
"""

from __future__ import annotations

import copy
import json
import logging
from pathlib import Path

logger = logging.getLogger(__name__)

# --------------------------------------------------------------------------
# Filesystem layout (relative to the project root, one level above src/)
# --------------------------------------------------------------------------
PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"
RAW_DATA_FILE = DATA_DIR / "epidemic_data.xlsx"
OUTPUT_DIR = PROJECT_ROOT / "output"
IMAGES_DIR = OUTPUT_DIR / "images"
FRAMES_DIR = IMAGES_DIR / "spatial_spread_frames"
PROCESSED_DATA_DIR = OUTPUT_DIR / "data"
RESULTS_DIR = OUTPUT_DIR / "results"
REPORTS_DIR = OUTPUT_DIR / "reports"
CONFIG_DIR = PROJECT_ROOT / "config"
CONFIG_FILE = CONFIG_DIR / "model_config.json"

# Population of Hubei Province used for the real-data analysis (assumption).
HUBEI_POPULATION = 58_500_000

# --------------------------------------------------------------------------
# Default model parameters
# A value of None for S0 means "N minus the other initial compartments".
# --------------------------------------------------------------------------
SI_DEFAULTS = {
    "N": 10000,
    "beta": 0.01,
    "r": 10.0,
    "S0": 9999,
    "I0": 1,
    "days": 200,
    "dt": 1.0,
}

SIR_DEFAULTS = {
    "N": 10000,
    "beta": 0.05,
    "gamma": 0.1,
    "S0": None,
    "I0": 1,
    "R0": 0,
    "days": 100,
    "dt": 1.0,
}

SEIR_DEFAULTS = {
    "N": 10000,
    "beta": 0.03,
    "sigma": 0.1,
    "gamma": 0.1,
    "r": 20.0,
    "S0": None,
    "E0": 0,
    "I0": 1,
    "R0": 0,
    "days": 180,
    "dt": 1.0,
    "latent_infectiousness": 0.0,
}

# Seven-state isolation model.  q, deltaI, gammaI are from the PRD; the other
# values are documented assumptions.  A rate of 0 disables that transition.
ISOLATION_SEIR_DEFAULTS = {
    "N": 10000,
    "beta": 0.3,
    "sigma": 0.2,
    "gamma": 0.1,
    "q": 0.000001,
    "deltaI": 0.13,
    "gammaI": 0.007,
    "lambda_val": 0.05,
    "deltaH": 0.05,
    "alpha": 0.05,
    "S0": None,
    "E0": 0,
    "I0": 10,
    "Sq0": 0,
    "Eq0": 0,
    "H0": 0,
    "R0": 0,
    "days": 70,
    "dt": 1.0,
}

SPATIAL_DEFAULTS = {
    "grid_size": 50,
    "num_individuals": 2500,
    "sigma": 2.0,
    "beta": 0.04,
    "transmission_distance": 4.0,
    "sigma_rate": 0.2,
    "gamma": 0.1,
    "v1": 1.0 / 5.0,
    "v2": 1.0 / 3.0,
    "isolation_duration": 14,
    "days": 120,
    "dt": 1.0,
    "initial_infected": 5,
    "seed": 42,
}

PIPELINE_DEFAULTS = {
    "incubation_days": 5,
    "hubei_population": HUBEI_POPULATION,
    "sensitivity_perturbations": [-0.2, -0.1, 0.1, 0.2],
    "sensitivity_parameters": ["beta", "r", "sigma", "gamma"],
    "frame_interval": 5,
    "random_seed": 42,
}


def get_default_config() -> dict:
    """Return a deep copy of every default parameter set."""
    return copy.deepcopy(
        {
            "si": SI_DEFAULTS,
            "sir": SIR_DEFAULTS,
            "seir": SEIR_DEFAULTS,
            "isolation_seir": ISOLATION_SEIR_DEFAULTS,
            "spatial": SPATIAL_DEFAULTS,
            "pipeline": PIPELINE_DEFAULTS,
        }
    )


def save_config(config: dict, path: Path | str = CONFIG_FILE) -> bool:
    """Write a configuration dictionary as JSON.  Returns False on I/O failure."""
    path = Path(path)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(config, handle, indent=2, ensure_ascii=False)
        return True
    except (OSError, TypeError, ValueError) as exc:
        logger.error("Could not write configuration file %s: %s", path, exc)
        return False


def load_config(path: Path | str = CONFIG_FILE) -> dict:
    """Load the JSON configuration, merging it over the defaults.

    If the file does not exist it is created with the default values.  Any
    unreadable or malformed file is reported in the log and the defaults are
    used instead, so the program never stops because of a bad config file.
    """
    defaults = get_default_config()
    path = Path(path)
    if not path.exists():
        logger.info("Configuration file not found; writing defaults to %s", path)
        save_config(defaults, path)
        return defaults
    try:
        with open(path, "r", encoding="utf-8") as handle:
            user_config = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        logger.warning("Could not read configuration %s (%s); using defaults.", path, exc)
        return defaults
    if not isinstance(user_config, dict):
        logger.warning("Configuration %s is not a JSON object; using defaults.", path)
        return defaults
    for section, values in user_config.items():
        if section not in defaults:
            logger.warning("Ignoring unknown configuration section '%s'", section)
            continue
        if isinstance(values, dict):
            defaults[section].update(values)
        else:
            logger.warning("Configuration section '%s' must be an object; ignored", section)
    return defaults
