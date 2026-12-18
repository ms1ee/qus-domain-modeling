"""Default configuration and JSON load/save helpers."""

import copy
import json
import os

DEFAULT_CONFIG = {
    "seed": 42,
    "si": {"N": 10000, "beta": 0.01, "r": 10, "S0": 9999, "I0": 1, "days": 200, "dt": 1.0},
    "sir": {
        "N": 10000, "beta": 0.05, "gamma": 0.1, "S0": 9999, "I0": 1, "R0": 0,
        "days": 100, "dt": 1.0,
    },
    "seir": {
        "N": 10000, "beta": 0.03, "sigma": 0.1, "gamma": 0.1, "r": 20,
        "S0": 9999, "E0": 0, "I0": 1, "R0": 0, "days": 160, "dt": 1.0,
        "latent_infectiousness": 0.0,
    },
    "isolation": {
        "N": 10000, "beta": 0.3, "sigma": 0.2, "gamma": 0.1, "q": 0.000001,
        "deltaI": 0.13, "gammaI": 0.007, "lambda_val": 0.01, "deltaH": 0.05,
        "alpha": 0.05, "S0": 9999, "E0": 0, "I0": 1, "Sq0": 0, "Eq0": 0,
        "H0": 0, "R0": 0, "days": 70, "dt": 0.1,
    },
    "spatial": {
        "grid_size": 50, "num_individuals": 2500, "sigma": 2.0, "beta": 0.04,
        "distance_threshold": 4.0, "sigma_rate": 0.1, "gamma": 0.1,
        "v1": 0.2, "v2": 1.0 / 3.0, "isolation_duration": 14, "days": 100,
        "dt": 1.0, "initial_infected": 10, "snapshot_interval": 5,
    },
    "data": {"raw_path": "data/epidemic_data.xlsx", "population": 58500000},
    "sensitivity": {"factors": [0.8, 0.9, 1.1, 1.2]},
}


def get_default_config() -> dict:
    """Return a deep copy of the default configuration."""
    return copy.deepcopy(DEFAULT_CONFIG)


def _deep_merge(base: dict, override: dict) -> dict:
    result = copy.deepcopy(base)
    for key, value in (override or {}).items():
        if isinstance(value, dict) and isinstance(result.get(key), dict):
            result[key] = _deep_merge(result[key], value)
        else:
            result[key] = value
    return result


def load_config(path=None) -> dict:
    """Load a JSON configuration, merged over the defaults. None returns defaults."""
    if path is None:
        return get_default_config()
    if not os.path.isfile(path):
        raise FileNotFoundError(f"configuration file not found: {path}")
    with open(path, "r", encoding="utf-8") as fh:
        user_cfg = json.load(fh)
    if not isinstance(user_cfg, dict):
        raise ValueError("configuration file must contain a JSON object")
    return _deep_merge(DEFAULT_CONFIG, user_cfg)


def save_config(config: dict, path: str) -> str:
    """Write configuration to a JSON file."""
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(config, fh, indent=2, ensure_ascii=False)
    return path
