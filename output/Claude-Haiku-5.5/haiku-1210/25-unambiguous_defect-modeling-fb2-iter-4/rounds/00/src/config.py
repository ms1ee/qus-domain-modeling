"""Project paths, default model parameters and JSON configuration handling.

The defaults reproduce the parameter values stated in the PRD. A JSON file
(config/model_config.json) may override any value section by section.
"""

import copy
import json
import logging
import os

LOGGER = logging.getLogger("epidemic_project")

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

DEFAULT_CONFIG = {
    "si": {
        "N": 10000,
        "beta": 0.01,
        "r": 10,
        "S0": 9999,
        "I0": 1,
        "days": 200,
        "dt": 0.1,
    },
    "sir": {
        "N": 10000,
        "beta": 0.05,
        "gamma": 0.1,
        "S0": 9999,
        "I0": 1,
        "R0": 0,
        "days": 100,
        "dt": 0.1,
    },
    "seir": {
        "N": 10000,
        "beta": 0.03,
        "sigma": 0.1,
        "gamma": 0.1,
        "contact_rate": 20,
        "S0": 9999,
        "E0": 0,
        "I0": 1,
        "R0": 0,
        "days": 180,
        "dt": 0.1,
        "latent_infectiousness": 0.0,
    },
    "isolation_seir": {
        "N": 10000,
        "beta": 0.6,
        "sigma": 0.1,
        "gamma": 0.1,
        "q": 1e-6,
        "deltaI": 0.13,
        "gammaI": 0.007,
        "lambda_val": 0.05,
        "deltaH": 0.05,
        "alpha": 0.2,
        "S0": 9980,
        "E0": 10,
        "I0": 10,
        "Sq0": 0,
        "Eq0": 0,
        "H0": 0,
        "R0": 0,
        "days": 70,
        "dt": 0.1,
    },
    "spatial": {
        "grid_size": 50,
        "num_individuals": 2500,
        "sigma": 2.0,
        "beta": 0.04,
        "transmission_distance": 4.0,
        "sigma_rate": 0.2,
        "gamma": 0.1,
        "v1": 0.2,
        "v2": 1.0 / 3.0,
        "isolation_duration": 14,
        "days": 100,
        "dt": 1.0,
        "initial_infected": 5,
        "seed": 2024,
        "isolation_enabled": True,
    },
    "estimation": {
        "population": 58500000,
        "latent_days": 5,
        "max_iterations": 1000,
        "tolerance": 1e-8,
    },
    "sensitivity": {
        "perturbations": [-20, -10, 10, 20],
    },
}


def get_paths(root=PROJECT_ROOT):
    """Return a dictionary of all input and output locations."""
    output = os.path.join(root, "output")
    return {
        "root": root,
        "raw_data": os.path.join(root, "data", "epidemic_data.xlsx"),
        "config": os.path.join(root, "config", "model_config.json"),
        "output": output,
        "images": os.path.join(output, "images"),
        "frames": os.path.join(output, "images", "spatial_spread_frames"),
        "data": os.path.join(output, "data"),
        "results": os.path.join(output, "results"),
        "reports": os.path.join(output, "reports"),
    }


def ensure_output_dirs(paths):
    """Create all output directories that do not yet exist."""
    for key in ("images", "frames", "data", "results", "reports"):
        os.makedirs(paths[key], exist_ok=True)


def load_config(path):
    """Load configuration overrides from a JSON file, merged over the defaults.

    Missing or malformed files fall back to the defaults with a warning.
    """
    config = copy.deepcopy(DEFAULT_CONFIG)
    if not path or not os.path.isfile(path):
        LOGGER.info("configuration file not found, using defaults: %s", path)
        return config
    try:
        with open(path, "r", encoding="utf-8") as handle:
            loaded = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        LOGGER.warning("cannot read configuration %s (%s); using defaults", path, exc)
        return config
    if not isinstance(loaded, dict):
        LOGGER.warning("configuration %s is not a JSON object; using defaults", path)
        return config
    for section, values in loaded.items():
        if isinstance(values, dict) and isinstance(config.get(section), dict):
            config[section].update(values)
        else:
            config[section] = values
    return config


def save_config(config, path):
    """Write a configuration dictionary to a JSON file."""
    directory = os.path.dirname(path)
    if directory:
        os.makedirs(directory, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(config, handle, indent=2, ensure_ascii=False)
    return path
