"""Default configuration, JSON loading and saving."""

import copy
import json
import os

HUBEI_POPULATION = 58_500_000
DEFAULT_DATA_FILE = os.path.join("data", "epidemic_data.xlsx")
DEFAULT_OUTPUT_DIR = "output"

DEFAULT_CONFIG = {
    "data_file": DEFAULT_DATA_FILE,
    "output_dir": DEFAULT_OUTPUT_DIR,
    "random_seed": 2024,
    "data": {
        "population": HUBEI_POPULATION,
        "incubation_days": 7,
        "fit_dt": 0.25,
    },
    "si": {
        "N": 10000, "beta": 0.01, "r": 10, "S0": 9999, "I0": 1,
        "days": 200, "dt": 0.1,
    },
    "sir": {
        "N": 10000, "beta": 0.05, "gamma": 0.1, "S0": 9999, "I0": 1,
        "R0": 0, "days": 100, "dt": 0.1,
    },
    "seir": {
        "N": 10000, "beta": 0.03, "sigma": 0.1, "gamma": 0.1, "S0": 9999,
        "E0": 0, "I0": 1, "R0": 0, "days": 160, "dt": 0.1,
        "latent_infectiousness": 0.0,
    },
    "isolation": {
        "N": 10000, "beta": 0.3, "sigma": 0.2, "gamma": 0.1, "q": 0.000001,
        "deltaI": 0.13, "gammaI": 0.007, "lambda_val": 0.05, "deltaH": 0.05,
        "alpha": 0.01, "S0": 9999, "E0": 0, "I0": 1, "Sq0": 0, "Eq0": 0,
        "H0": 0, "R0": 0, "days": 70, "dt": 0.1,
    },
    "spatial": {
        "grid_size": 50, "num_individuals": 2500, "sigma": 2.0, "beta": 0.04,
        "sigma_rate": 0.2, "gamma": 0.1, "v1": 0.2, "v2": 1.0 / 3.0,
        "isolation_duration": 14, "days": 120, "dt": 1.0,
        "initial_infected": 5, "contact_scale": 1.0,
        "latent_infectious": False, "record_history": True, "seed": 2024,
    },
    "sensitivity": {
        "base_seir": {
            "N": 10000, "beta": 0.3, "sigma": 0.2, "gamma": 0.1, "S0": 9999,
            "E0": 0, "I0": 1, "R0": 0, "days": 160, "dt": 0.1,
            "latent_infectiousness": 0.0,
        },
        "parameters": ["beta", "sigma", "gamma"],
        "variations": [-20, -10, 10, 20],
    },
}


def get_default_config():
    """Return a deep copy of the default configuration."""
    return copy.deepcopy(DEFAULT_CONFIG)


def _deep_update(base, override):
    """Recursively merge ``override`` into ``base`` and return ``base``."""
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(base.get(key), dict):
            _deep_update(base[key], value)
        else:
            base[key] = value
    return base


def load_config(path=None):
    """Return the default configuration updated with the JSON file at ``path``.

    Raises:
        FileNotFoundError: If ``path`` is given but does not exist.
        ValueError: If the file is not valid JSON or not a JSON object.
    """
    cfg = get_default_config()
    if path is None:
        return cfg
    if not os.path.isfile(path):
        raise FileNotFoundError(f"configuration file not found: {path}")
    try:
        with open(path, encoding="utf-8") as handle:
            user = json.load(handle)
    except json.JSONDecodeError as exc:
        raise ValueError(f"invalid JSON in {path}: {exc}") from exc
    if not isinstance(user, dict):
        raise ValueError("configuration file must contain a JSON object")
    return _deep_update(cfg, user)


def save_config(path, cfg):
    """Write the configuration dictionary to ``path`` as formatted JSON."""
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(cfg, handle, indent=2, ensure_ascii=False)
    return path
