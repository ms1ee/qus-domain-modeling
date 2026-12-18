"""Default model configuration and JSON configuration file handling."""

import copy
import json
import os

DEFAULT_CONFIG = {
    "si": {
        "N": 10000,
        "beta": 0.01,
        "r": 10.0,
        "S0": None,
        "I0": 1.0,
        "days": 200,
        "dt": 0.1,
    },
    "sir": {
        "N": 10000,
        "beta": 0.05,
        "gamma": 0.1,
        "S0": None,
        "I0": 1.0,
        "R0": 0.0,
        "days": 100,
        "dt": 0.1,
    },
    "seir": {
        "N": 10000,
        "beta": 0.03,
        "sigma": 0.1,
        "gamma": 0.1,
        "S0": None,
        "E0": 0.0,
        "I0": 1.0,
        "R0": 0.0,
        "days": 160,
        "dt": 0.1,
        "latent_infectiousness": 0.0,
    },
    "isolation": {
        "N": 10000,
        "beta": 0.5,
        "sigma": 0.1,
        "gamma": 0.1,
        "q": 0.000001,
        "deltaI": 0.13,
        "gammaI": 0.007,
        "lambda_val": 0.05,
        "deltaH": 0.1,
        "alpha": 0.02,
        "S0": 9999.0,
        "E0": 0.0,
        "I0": 1.0,
        "Sq0": 0.0,
        "Eq0": 0.0,
        "H0": 0.0,
        "R0": 0.0,
        "days": 70,
        "dt": 0.1,
    },
    "spatial": {
        "grid_size": 50,
        "num_individuals": 2500,
        "sigma": 2.0,
        "beta": 0.04,
        "sigma_rate": 0.2,
        "gamma": 0.1,
        "v1": 0.2,
        "v2": 1.0 / 3.0,
        "isolation_duration": 14,
        "days": 100,
        "dt": 1.0,
        "initial_infected": 10,
        "transmission_distance_scale": 1.0,
        "seed": 42,
        "frame_interval": 5,
    },
    "data": {
        "raw_path": "data/epidemic_data.xlsx",
        "population": 58500000,
        "latent_days": 5,
    },
    "sensitivity": {
        "factors": [0.8, 0.9, 1.1, 1.2],
    },
    "latent": {
        "beta_values": [0.03, 0.3],
    },
}


def default_config():
    """Return a deep copy of the default configuration."""
    return copy.deepcopy(DEFAULT_CONFIG)


def _merge(base, override):
    """Recursively merge ``override`` into a copy of ``base``."""
    result = copy.deepcopy(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(result.get(key), dict):
            result[key] = _merge(result[key], value)
        else:
            result[key] = value
    return result


def load_config(path=None):
    """Load a JSON configuration file merged over the defaults.

    Missing files fall back to the defaults. Malformed JSON raises ValueError.
    """
    config = default_config()
    if path is None or not os.path.isfile(path):
        return config
    try:
        with open(path, "r", encoding="utf-8") as handle:
            user_config = json.load(handle)
    except json.JSONDecodeError as exc:
        raise ValueError(f"malformed JSON configuration {path}: {exc}") from exc
    if not isinstance(user_config, dict):
        raise ValueError("configuration file must contain a JSON object")
    return _merge(config, user_config)


def save_config(config, path):
    """Write the configuration as formatted JSON."""
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(config, handle, indent=2)
    return path
