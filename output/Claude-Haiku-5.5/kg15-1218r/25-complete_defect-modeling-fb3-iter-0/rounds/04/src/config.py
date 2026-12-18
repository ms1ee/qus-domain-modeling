"""Project paths, default model parameters and JSON configuration handling.

All paths are resolved relative to the project root, which is the parent
directory of the ``src`` folder.
"""

import copy
import json
import logging
import os

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(PROJECT_ROOT, "data")
RAW_DATA_PATH = os.path.join(DATA_DIR, "epidemic_data.xlsx")
CONFIG_DIR = os.path.join(PROJECT_ROOT, "config")
PARAMETER_FILE = os.path.join(CONFIG_DIR, "model_parameters.json")
OUTPUT_DIR = os.path.join(PROJECT_ROOT, "output")
IMAGE_DIR = os.path.join(OUTPUT_DIR, "images")
FRAME_DIR = os.path.join(IMAGE_DIR, "spatial_spread_frames")
PROCESSED_DIR = os.path.join(OUTPUT_DIR, "data")
RESULT_DIR = os.path.join(OUTPUT_DIR, "results")
REPORT_DIR = os.path.join(OUTPUT_DIR, "reports")

# Default parameters taken from the PRD. Each section corresponds to one module.
DEFAULT_PARAMETERS = {
    "SI": {
        "N": 10000, "beta": 0.01, "r": 10, "S0": 9999, "I0": 1,
        "days": 200, "dt": 1.0,
    },
    "SIR": {
        "N": 10000, "beta": 0.05, "gamma": 0.1, "S0": 9999, "I0": 1,
        "R0": 0, "days": 100, "dt": 1.0,
    },
    "SEIR": {
        "N": 10000, "beta": 0.03, "sigma": 0.1, "gamma": 0.1, "S0": 9999,
        "E0": 0, "I0": 1, "R0": 0, "days": 160, "dt": 1.0,
        "latent_infectiousness": 0.0,
    },
    "ISOLATION_SEIR": {
        "N": 10000, "beta": 0.03, "sigma": 0.1, "gamma": 0.1, "q": 1e-6,
        "deltaI": 0.13, "gammaI": 0.007, "lambda_val": 0.02, "deltaH": 0.05,
        "alpha": 0.01, "S0": 9999, "E0": 0, "I0": 1, "Sq0": 0, "Eq0": 0,
        "H0": 0, "R0": 0, "days": 70, "dt": 1.0,
    },
    "SPATIAL": {
        "grid_size": 50, "num_individuals": 2500, "sigma": 2.0, "beta": 0.04,
        "sigma_rate": 0.2, "gamma": 0.1, "v1": 0.2, "v2": 1.0 / 3.0,
        "isolation_duration": 14, "days": 100, "dt": 1.0,
        "initial_infected": 10, "seed": 42,
    },
    "DATA": {
        "population": 58500000, "incubation_days": 5, "fit_dt": 0.5,
        "algorithm": "trf", "convergence_tolerance": 1e-10,
    },
    "SENSITIVITY": {"perturbation_ratio": 0.1},
    "LATENT": {"latent_infectiousness": 0.5},
}


def configure_logging(level=logging.INFO):
    """Configure a simple console logger for the whole program."""
    logging.basicConfig(
        level=level,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )


def get_default_parameters():
    """Return a deep copy of the default parameter dictionary."""
    return copy.deepcopy(DEFAULT_PARAMETERS)


def load_parameters(path=PARAMETER_FILE):
    """Load parameters from a JSON file, merging them over the defaults.

    Unreadable or malformed files are reported with a warning and the
    defaults are returned instead.
    """
    logger = logging.getLogger(__name__)
    params = get_default_parameters()
    if not os.path.isfile(path):
        return params
    try:
        with open(path, "r", encoding="utf-8") as handle:
            loaded = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        logger.warning("Cannot read configuration %s (%s); using defaults", path, exc)
        return params
    if not isinstance(loaded, dict):
        logger.warning("Configuration %s is not a JSON object; using defaults", path)
        return params
    for section, values in loaded.items():
        if section in params and isinstance(values, dict):
            params[section].update(values)
        else:
            logger.warning("Ignoring unknown configuration section '%s'", section)
    return params


def save_parameters(params, path=PARAMETER_FILE):
    """Write the parameter dictionary to a JSON file."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(params, handle, indent=2)
    return path


def ensure_output_dirs():
    """Create every output directory used by the program."""
    for directory in (PROCESSED_DIR, RESULT_DIR, REPORT_DIR, FRAME_DIR):
        os.makedirs(directory, exist_ok=True)
