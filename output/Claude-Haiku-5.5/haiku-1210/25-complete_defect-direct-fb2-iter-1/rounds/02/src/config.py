"""Project-wide configuration: paths, default model parameters and JSON I/O.

The default values reproduce the parameters given in the PRD.
"""

import copy
import json
import os

PROJECT_ROOT = os.path.abspath(
    os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir)
)
DATA_DIR = os.path.join(PROJECT_ROOT, "data")
RAW_DATA_PATH = os.path.join(DATA_DIR, "epidemic_data.xlsx")
OUTPUT_DIR = os.path.join(PROJECT_ROOT, "output")
IMAGES_DIR = os.path.join(OUTPUT_DIR, "images")
FRAMES_DIR = os.path.join(IMAGES_DIR, "spatial_spread_frames")
PROCESSED_DIR = os.path.join(OUTPUT_DIR, "data")
RESULTS_DIR = os.path.join(OUTPUT_DIR, "results")
REPORTS_DIR = os.path.join(OUTPUT_DIR, "reports")
CONFIG_PATH = os.path.join(OUTPUT_DIR, "config_used.json")

# Approximate population of Hubei Province used for the real-data modelling.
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
        "N": HUBEI_POPULATION, "beta": 0.3, "sigma": 0.2, "gamma": 0.1,
        "q": 1e-6, "deltaI": 0.13, "gammaI": 0.007, "lambda_val": 0.05,
        "deltaH": 0.1, "alpha": 0.1, "E0": 800, "I0": 400, "Sq0": 0,
        "Eq0": 0, "H0": 0, "R0": 0, "days": 70, "dt": 1.0,
    },
    "spatial": {
        "grid_size": 50, "num_individuals": 2500, "sigma": 2.0,
        "beta": 0.04, "sigma_rate": 0.2, "gamma": 0.1, "v1": 0.2,
        "v2": 1.0 / 3.0, "isolation_duration": 14, "days": 100, "dt": 1.0,
        "initial_infected": 5, "seed": 2024, "snapshot_interval": 10,
    },
    "data": {
        "population": HUBEI_POPULATION,
        "latent_days": 5.0,
        "dt_fit": 0.1,
    },
    "evaluation": {
        "sensitivity_factors": [0.8, 0.9, 1.0, 1.1, 1.2],
        "latent_infectivity": [0.0, 0.5, 1.0],
        "spatial_repeats": 3,
    },
}


def get_default_config():
    """Return a deep copy of the default configuration."""
    return copy.deepcopy(DEFAULT_CONFIG)


def load_config(path=None):
    """Load a JSON configuration file merged over the defaults.

    Args:
        path: Optional path to a JSON file. ``None`` returns the defaults.

    Returns:
        dict: The merged configuration.

    Raises:
        OSError: If the file does not exist.
        ValueError: If the JSON is malformed or has the wrong structure.
    """
    config = get_default_config()
    if path is None:
        return config
    if not os.path.isfile(path):
        raise OSError(f"configuration file not found: {path}")
    try:
        with open(path, "r", encoding="utf-8") as handle:
            user = json.load(handle)
    except json.JSONDecodeError as exc:
        raise ValueError(f"invalid JSON in {path}: {exc}") from exc
    if not isinstance(user, dict):
        raise ValueError("configuration root must be a JSON object")
    for section, values in user.items():
        if (section in config and isinstance(config[section], dict)
                and isinstance(values, dict)):
            config[section].update(values)
        else:
            config[section] = values
    return config


def save_config(config, path=CONFIG_PATH):
    """Write the configuration as formatted JSON."""
    directory = os.path.dirname(path)
    if directory:
        os.makedirs(directory, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(config, handle, indent=2, ensure_ascii=False)
    return path


def ensure_output_dirs():
    """Create every output directory required by the PRD."""
    for directory in (IMAGES_DIR, FRAMES_DIR, PROCESSED_DIR, RESULTS_DIR,
                      REPORTS_DIR, DATA_DIR):
        os.makedirs(directory, exist_ok=True)
