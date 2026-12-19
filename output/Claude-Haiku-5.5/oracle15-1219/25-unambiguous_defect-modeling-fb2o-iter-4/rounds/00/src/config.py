"""Project paths, default model parameters and JSON configuration persistence."""

import copy
import json
import logging
import os

logger = logging.getLogger(__name__)

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(SRC_DIR)

# Input locations
DATA_DIR = os.path.join(PROJECT_ROOT, "data")
RAW_DATA_FILE = os.path.join(DATA_DIR, "epidemic_data.xlsx")
BACKUP_DIR = os.path.join(DATA_DIR, "backup")
CONFIG_DIR = os.path.join(PROJECT_ROOT, "config")
CONFIG_FILE = os.path.join(CONFIG_DIR, "model_parameters.json")

# Output locations (see PRD section 5.5)
OUTPUT_DIR = os.path.join(PROJECT_ROOT, "output")
IMAGES_DIR = os.path.join(OUTPUT_DIR, "images")
FRAMES_DIR = os.path.join(IMAGES_DIR, "spatial_spread_frames")
PROCESSED_DIR = os.path.join(OUTPUT_DIR, "data")
RESULTS_DIR = os.path.join(OUTPUT_DIR, "results")
REPORTS_DIR = os.path.join(OUTPUT_DIR, "reports")

SI_IMAGE = os.path.join(IMAGES_DIR, "SI_model_result.png")
SIR_IMAGE = os.path.join(IMAGES_DIR, "SIR_model_result.png")
SEIR_IMAGE = os.path.join(IMAGES_DIR, "SEIR_model_result.png")
ISOLATION_IMAGE = os.path.join(IMAGES_DIR, "isolation_comparison.png")
SPATIAL_TIMESERIES_IMAGE = os.path.join(IMAGES_DIR, "spatial_brownian_timeseries.png")
MODEL_FIT_IMAGE = os.path.join(IMAGES_DIR, "model_fit_comparison.png")

SEIR_SUMMARY_FILE = os.path.join(PROCESSED_DIR, "seir_summary.txt")
PARAMETER_FILE = os.path.join(RESULTS_DIR, "parameter_estimation.txt")
SENSITIVITY_CSV = os.path.join(RESULTS_DIR, "sensitivity_analysis.csv")
SENSITIVITY_SUMMARY = os.path.join(RESULTS_DIR, "sensitivity_analysis_summary.txt")
MODEL_COMPARISON_FILE = os.path.join(RESULTS_DIR, "model_comparison.txt")
LATENT_PERIOD_FILE = os.path.join(RESULTS_DIR, "latent_period_comparison.txt")
ISOLATION_STRATEGY_FILE = os.path.join(RESULTS_DIR, "isolation_strategy_comparison.txt")
ANALYSIS_SUMMARY_FILE = os.path.join(REPORTS_DIR, "analysis_summary.txt")

DEFAULT_PARAMETERS = {
    "si": {
        "N": 10000, "beta": 0.01, "r": 10.0, "S0": 9999, "I0": 1,
        "days": 200, "dt": 1.0,
    },
    "sir": {
        "N": 10000, "beta": 0.05, "gamma": 0.1, "S0": 9999, "I0": 1,
        "R0": 0, "days": 100, "dt": 1.0,
    },
    "seir": {
        "N": 10000, "beta": 0.03, "sigma": 0.1, "gamma": 0.1,
        "contact_rate": 20.0, "S0": 9999, "E0": 0, "I0": 1, "R0": 0,
        "days": 180, "dt": 1.0, "infectious_in_latent_period": False,
        "latent_infectiousness": 0.5,
    },
    "isolation_seir": {
        "N": 10000, "beta": 0.25, "sigma": 0.2, "gamma": 0.1, "q": 1e-6,
        "deltaI": 0.13, "gammaI": 0.007, "lambda_val": 0.01, "deltaH": 0.05,
        "alpha": 0.1, "S0": 9989, "E0": 10, "I0": 1, "Sq0": 0, "Eq0": 0,
        "H0": 0, "R0": 0, "days": 70, "dt": 1.0,
    },
    "spatial": {
        "grid_size": 50, "num_individuals": 2500, "sigma": 2.0, "beta": 0.04,
        "sigma_rate": 0.1, "gamma": 0.1, "v1": 0.2,
        "v2": 0.3333333333333333, "isolation_duration": 14, "days": 120,
        "dt": 1.0, "initial_infected": 10, "transmission_distance": 4.0,
        "seed": 42,
    },
    "data": {"population": 58500000, "latent_days": 7},
    "visualization": {"frame_stride": 5},
    "sensitivity": {"perturbation_range": 0.2},
}


def get_default_parameters():
    """Return a deep copy of the default parameter set."""
    return copy.deepcopy(DEFAULT_PARAMETERS)


def _deep_merge(base, override):
    """Recursively merge ``override`` into ``base`` and return ``base``."""
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(base.get(key), dict):
            _deep_merge(base[key], value)
        else:
            base[key] = value
    return base


def load_parameters(path=CONFIG_FILE):
    """Load JSON parameters merged over the defaults.

    Missing or malformed files fall back to the defaults with an error log.
    """
    params = get_default_parameters()
    if not path or not os.path.isfile(path):
        logger.info("no configuration file found, using default parameters")
        return params
    try:
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
        if not isinstance(data, dict):
            raise ValueError("top-level JSON value must be an object")
    except (OSError, ValueError) as exc:
        logger.error("could not read configuration %s (%s); using defaults", path, exc)
        return params
    return _deep_merge(params, data)


def save_parameters(params, path=CONFIG_FILE):
    """Write the parameter dictionary as formatted JSON."""
    directory = os.path.dirname(path)
    if directory:
        os.makedirs(directory, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(params, handle, indent=2)
    logger.info("saved configuration to %s", path)
    return path


def ensure_output_directories():
    """Create every data, result, image and report directory if missing."""
    for directory in (DATA_DIR, BACKUP_DIR, CONFIG_DIR, IMAGES_DIR, FRAMES_DIR,
                      PROCESSED_DIR, RESULTS_DIR, REPORTS_DIR):
        os.makedirs(directory, exist_ok=True)
