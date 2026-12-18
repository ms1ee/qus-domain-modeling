"""Project paths, default model parameters, JSON configuration and text output helpers."""

import copy
import json
import logging
import os

logger = logging.getLogger(__name__)

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(PROJECT_ROOT, "data")
RAW_DATA_FILE = os.path.join(DATA_DIR, "epidemic_data.xlsx")
OUTPUT_DIR = os.path.join(PROJECT_ROOT, "output")
IMAGES_DIR = os.path.join(OUTPUT_DIR, "images")
FRAMES_DIR = os.path.join(IMAGES_DIR, "spatial_spread_frames")
PROCESSED_DIR = os.path.join(OUTPUT_DIR, "data")
RESULTS_DIR = os.path.join(OUTPUT_DIR, "results")
REPORTS_DIR = os.path.join(OUTPUT_DIR, "reports")
CONFIG_FILE = os.path.join(PROJECT_ROOT, "config", "model_parameters.json")

OUTPUT_SUBDIRS = (IMAGES_DIR, FRAMES_DIR, PROCESSED_DIR, RESULTS_DIR, REPORTS_DIR)

# Default parameter sets used by the main program. Each section maps directly onto
# the configuration keys accepted by the corresponding model class.
DEFAULT_PARAMETERS = {
    "si": {
        "N": 10000, "beta": 0.01, "r": 10.0, "S0": 9999, "I0": 1, "days": 200, "dt": 1.0,
    },
    "sir": {
        "N": 10000, "beta": 0.05, "gamma": 0.1, "S0": 9999, "I0": 1, "R0": 0,
        "days": 100, "dt": 1.0,
    },
    "seir": {
        "N": 10000, "beta": 0.03, "sigma": 0.1, "gamma": 0.1, "r": 20.0,
        "S0": 9999, "E0": 0, "I0": 1, "R0": 0, "days": 180, "dt": 1.0,
        "include_latent_infectiousness": False, "latent_infectiousness": 0.5,
    },
    "isolation_seir": {
        "N": 10000, "beta": 0.6, "sigma": 0.1, "gamma": 0.1, "q": 0.000001,
        "deltaI": 0.13, "gammaI": 0.007, "lambda_val": 0.02, "deltaH": 0.05, "alpha": 0.05,
        "S0": 9990, "E0": 0, "I0": 10, "Sq0": 0, "Eq0": 0, "H0": 0, "R0": 0,
        "days": 70, "dt": 1.0,
    },
    "spatial": {
        "grid_size": 50, "num_individuals": 2500, "sigma": 2.0, "beta": 0.04,
        "transmission_distance": 4.0, "sigma_rate": 0.1, "gamma": 0.1,
        "v1": 0.2, "v2": 0.3333333333333333, "isolation_duration": 14,
        "days": 120, "dt": 1.0, "initial_infected": 10, "frame_interval": 5, "seed": 2024,
    },
    "estimation": {"method": "least_squares", "max_iterations": 200, "tolerance": 1e-8},
    "data": {"population": 58500000, "incubation_days": 5},
    "sensitivity": {"variations": [-0.2, -0.1, 0.1, 0.2]},
}


def ensure_output_dirs():
    """Create every output directory required by the project."""
    for directory in OUTPUT_SUBDIRS:
        os.makedirs(directory, exist_ok=True)


def save_parameters(path, params):
    """Write the parameter dictionary to a JSON file and return the path."""
    directory = os.path.dirname(path)
    if directory:
        os.makedirs(directory, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(params, handle, indent=4)
    return path


def load_parameters(path=CONFIG_FILE):
    """Load parameter sets from JSON, merging them over the defaults.

    If the file does not exist it is created with the defaults. A malformed file is
    reported in the log and the defaults are used instead.
    """
    defaults = copy.deepcopy(DEFAULT_PARAMETERS)
    if not os.path.isfile(path):
        save_parameters(path, defaults)
        return defaults
    try:
        with open(path, encoding="utf-8") as handle:
            loaded = json.load(handle)
        if not isinstance(loaded, dict):
            raise ValueError("top-level JSON value must be an object")
    except (OSError, ValueError) as exc:
        logger.error("Could not read configuration %s (%s); using defaults", path, exc)
        return defaults
    for section, values in defaults.items():
        if isinstance(loaded.get(section), dict):
            values.update(loaded[section])
    return defaults


def write_text(path, lines):
    """Write a list of lines to a UTF-8 text file, creating parent folders if needed."""
    directory = os.path.dirname(path)
    if directory:
        os.makedirs(directory, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(str(line) for line in lines) + "\n")
    return path
