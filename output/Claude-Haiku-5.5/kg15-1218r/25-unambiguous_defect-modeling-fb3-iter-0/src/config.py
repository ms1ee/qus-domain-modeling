"""Default model parameters, JSON configuration handling and output layout."""

import copy
import json
import logging
import os

logger = logging.getLogger(__name__)

HUBEI_POPULATION = 58500000

DEFAULT_PARAMETERS = {
    "SI": {
        "N": 10000, "beta": 0.01, "r": 10.0, "S0": 9999, "I0": 1,
        "days": 200, "dt": 0.1,
    },
    "SIR": {
        "N": 10000, "beta": 0.05, "gamma": 0.1, "S0": None, "I0": 1, "R0": 0,
        "days": 100, "dt": 0.1,
    },
    "SEIR": {
        "N": 10000, "beta": 0.03, "sigma": 0.1, "gamma": 0.1, "r": 20.0,
        "S0": None, "E0": 0, "I0": 1, "R0": 0, "months": 6, "days": None,
        "dt": 0.1, "latent_infectiousness": False,
        "latent_infectiousness_factor": 0.5,
    },
    "ISOLATION": {
        "N": 10000, "beta": 0.4, "sigma": 0.2, "gamma": 0.1, "q": 1e-6,
        "deltaI": 0.13, "gammaI": 0.007, "lambda_val": 0.02, "deltaH": 0.05,
        "alpha": 0.05, "S0": None, "E0": 0, "I0": 1, "Sq0": 0, "Eq0": 0,
        "H0": 0, "R0": 0, "days": 70, "dt": 0.1,
    },
    "SPATIAL": {
        "grid_size": 50, "num_individuals": 2500, "sigma": 2.0, "beta": 0.04,
        "sigma_rate": 0.1, "gamma": 0.1, "v1": 0.2, "v2": 1.0 / 3.0,
        "isolation_duration": 14, "days": 100, "dt": 1.0, "initial_infected": 5,
        "transmission_distance": 4.0, "snapshot_interval": 5,
    },
    "REAL_DATA": {
        "N": HUBEI_POPULATION, "incubation_days": 5,
        "algorithm": "least_squares", "max_iterations": 300,
    },
    "SENSITIVITY": {
        "variation_range": 0.2,
        "parameters": ["beta", "sigma", "gamma", "r"],
    },
}


def default_parameters():
    """Return a fresh deep copy of the default parameter set."""
    return copy.deepcopy(DEFAULT_PARAMETERS)


def build_output_paths(output_dir):
    """Return the standard output locations as a dict."""
    images = os.path.join(output_dir, "images")
    return {
        "output": output_dir,
        "images": images,
        "frames": os.path.join(images, "spatial_spread_frames"),
        "data": os.path.join(output_dir, "data"),
        "results": os.path.join(output_dir, "results"),
        "reports": os.path.join(output_dir, "reports"),
        "config": os.path.join(output_dir, "config"),
    }


def ensure_output_dirs(paths):
    """Create every directory in ``paths``."""
    for key, path in paths.items():
        if key != "output":
            os.makedirs(path, exist_ok=True)


def save_config(path, params):
    """Save the parameter set as JSON."""
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(params, handle, indent=2)
    return path


def load_config(path):
    """Load a JSON parameter file, merged over the defaults.

    On any read or parse error the defaults are returned and the error is logged.
    """
    params = default_parameters()
    if not os.path.isfile(path):
        logger.info("Config file %s not found; using defaults", path)
        return params
    try:
        with open(path, "r", encoding="utf-8") as handle:
            loaded = json.load(handle)
        if not isinstance(loaded, dict):
            raise ValueError("top-level JSON value must be an object")
    except (OSError, ValueError) as exc:
        logger.error("Could not load config %s: %s; using defaults", path, exc)
        return params
    for section, values in loaded.items():
        if isinstance(values, dict) and isinstance(params.get(section), dict):
            params[section].update(values)
        else:
            params[section] = values
    return params
