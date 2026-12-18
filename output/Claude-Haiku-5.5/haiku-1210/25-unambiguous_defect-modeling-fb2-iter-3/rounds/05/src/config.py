"""Default configuration values and JSON configuration loading."""

import copy
import json
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"
OUTPUT_DIR = PROJECT_ROOT / "output"
RAW_DATA_FILE = DATA_DIR / "epidemic_data.xlsx"
CONFIG_FILE = PROJECT_ROOT / "config" / "model_config.json"

DEFAULT_CONFIG = {
    "si": {
        "N": 10000,
        "beta": 0.01,
        "r": 10.0,
        "S0": 9999,
        "I0": 1,
        "days": 200,
        "dt": 0.1,
    },
    "sir": {
        "N": 10000,
        "beta": 0.05,
        "gamma": 0.1,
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
        "r": 20.0,
        "epsilon": 0.0,
        "E0": 0,
        "I0": 1,
        "R0": 0,
        "days": 180,
        "dt": 0.1,
    },
    "isolation": {
        "N": 10000,
        "beta": 0.03,
        "r": 20.0,
        "sigma": 0.1,
        "gamma": 0.1,
        "q": 0.000001,
        "deltaI": 0.13,
        "gammaI": 0.007,
        "lambda_val": 0.0714285714,
        "deltaH": 0.0714285714,
        "alpha": 0.01,
        "E0": 0,
        "I0": 1,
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
        "sigma_rate": 0.1,
        "gamma": 0.1,
        "v1": 0.2,
        "v2": 0.3333333333,
        "isolation_duration": 14,
        "days": 100,
        "dt": 1.0,
        "initial_infected": 5,
        "transmission_distance": 4.0,
        "seed": 2024,
    },
    "data": {
        "population": 58500000,
        "latent_days": 5,
        "estimation_method": "least_squares",
    },
}


def load_config(path=None):
    """Load a JSON configuration and merge it over the defaults.

    Parameters
    ----------
    path : str or Path, optional
        JSON file. If None, ``config/model_config.json`` is used when it
        exists; otherwise the built-in defaults are returned.

    Raises
    ------
    ValueError
        If the file exists but is not valid JSON or has a wrong structure.
    """
    config = copy.deepcopy(DEFAULT_CONFIG)
    target = Path(path) if path is not None else CONFIG_FILE
    if not target.is_file():
        if path is not None:
            raise ValueError(f"configuration file not found: {target}")
        return config
    try:
        with open(target, "r", encoding="utf-8") as handle:
            user = json.load(handle)
    except json.JSONDecodeError as exc:
        raise ValueError(f"invalid JSON in {target}: {exc}") from exc
    if not isinstance(user, dict):
        raise ValueError("configuration root must be a JSON object")
    for section, values in user.items():
        if section not in config:
            config[section] = values
        elif isinstance(values, dict) and isinstance(config[section], dict):
            config[section].update(values)
        else:
            raise ValueError(f"section '{section}' has an invalid format")
    return config


def write_default_config(path):
    """Write the default configuration as a JSON file."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    with open(target, "w", encoding="utf-8") as handle:
        json.dump(DEFAULT_CONFIG, handle, indent=2, ensure_ascii=False)
    return str(target)
