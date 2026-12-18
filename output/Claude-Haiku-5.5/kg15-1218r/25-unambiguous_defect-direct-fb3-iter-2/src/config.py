"""Project configuration: default model parameters, file locations and JSON helpers.

Every path is resolved relative to the project root (the parent of ``src``) so the
program can be started from any working directory.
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
PROCESSED_DATA_DIR = OUTPUT_DIR / "data"
RESULTS_DIR = OUTPUT_DIR / "results"
REPORTS_DIR = OUTPUT_DIR / "reports"
CONFIG_DIR = OUTPUT_DIR / "config"
CONFIG_FILE = CONFIG_DIR / "model_parameters.json"

# Approximate population of Hubei Province used for the real-data models.
HUBEI_POPULATION = 58_500_000

SI_DEFAULTS = {
    "N": 10000,
    "beta": 0.01,
    "r": 10,
    "S0": 9999,
    "I0": 1,
    "days": 200,
    "dt": 0.1,
}

SIR_DEFAULTS = {
    "N": 10000,
    "beta": 0.05,
    "gamma": 0.1,
    "S0": 9999,
    "I0": 1,
    "R0": 0,
    "days": 100,
    "dt": 0.1,
}

SEIR_DEFAULTS = {
    "N": 10000,
    "beta": 0.03,
    "sigma": 0.1,
    "gamma": 0.1,
    "r": 20,
    "S0": 9999,
    "E0": 0,
    "I0": 1,
    "R0": 0,
    "days": 180,
    "dt": 0.1,
    "epsilon": 0.0,  # relative infectiousness of exposed (latent) individuals
}

ISOLATION_DEFAULTS = {
    "N": HUBEI_POPULATION,
    "beta": 0.3,
    "sigma": 0.2,
    "gamma": 0.1,
    "q": 0.000001,
    "deltaI": 0.13,
    "gammaI": 0.007,
    "lambda_val": 0.1,
    "deltaH": 0.1,
    "alpha": 0.1,
    "S0": HUBEI_POPULATION - 100,
    "E0": 0,
    "I0": 100,
    "Sq0": 0,
    "Eq0": 0,
    "H0": 0,
    "R0": 0,
    "days": 70,
    "dt": 0.1,
}

SPATIAL_DEFAULTS = {
    "grid_size": 50,
    "num_individuals": 2500,
    "sigma": 2.0,
    "beta": 0.04,
    "sigma_rate": 0.2,
    "gamma": 0.1,
    "v1": 1.0 / 5.0,
    "v2": 1.0 / 3.0,
    "isolation_duration": 14,
    "days": 100,
    "dt": 1.0,
    "initial_infected": 10,
    "transmission_distance": 4.0,
    "latent_infectiousness": 0.0,
    "snapshot_interval": 10,
    "seed": 42,
}

DATA_DEFAULTS = {
    "population": HUBEI_POPULATION,
    "latent_days": 5,
    "estimation_dt": 0.1,
}


def default_parameters() -> dict:
    """Return a fresh deep copy of all default parameter sections."""
    return copy.deepcopy(
        {
            "si": SI_DEFAULTS,
            "sir": SIR_DEFAULTS,
            "seir": SEIR_DEFAULTS,
            "isolation": ISOLATION_DEFAULTS,
            "spatial": SPATIAL_DEFAULTS,
            "data": DATA_DEFAULTS,
        }
    )


def ensure_output_dirs() -> None:
    """Create every output directory of the project (idempotent)."""
    for directory in (
        OUTPUT_DIR,
        IMAGES_DIR,
        FRAMES_DIR,
        PROCESSED_DATA_DIR,
        RESULTS_DIR,
        REPORTS_DIR,
        CONFIG_DIR,
    ):
        directory.mkdir(parents=True, exist_ok=True)


def save_config(path=CONFIG_FILE, parameters=None) -> Path:
    """Write the parameter sections to a JSON file and return its path."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    data = parameters if parameters is not None else default_parameters()
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=2, ensure_ascii=False)
    logger.info("configuration written to %s", path)
    return path


def load_config(path=None) -> dict:
    """Load parameter overrides from a JSON file, merged onto the defaults.

    Missing or malformed files are reported in the log and the defaults are returned,
    so the program never stops because of a bad configuration file.
    """
    params = default_parameters()
    if path is None:
        return params
    path = Path(path)
    if not path.is_file():
        logger.info("configuration file %s not found; using defaults", path)
        return params
    try:
        with open(path, "r", encoding="utf-8") as fh:
            loaded = json.load(fh)
    except (OSError, json.JSONDecodeError) as exc:
        logger.error("cannot read configuration file %s: %s", path, exc)
        return params
    if not isinstance(loaded, dict):
        logger.error("configuration file %s must contain a JSON object", path)
        return params
    for section, values in loaded.items():
        if section in params and isinstance(values, dict):
            params[section].update(values)
        else:
            logger.warning("ignoring unknown configuration section %r", section)
    return params
