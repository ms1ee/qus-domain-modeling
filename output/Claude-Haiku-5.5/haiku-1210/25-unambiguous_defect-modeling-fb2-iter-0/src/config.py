"""Project paths and default parameter configuration (JSON-backed)."""

import copy
import json
import logging
from pathlib import Path

logger = logging.getLogger(__name__)

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_FILE = PROJECT_ROOT / "data" / "epidemic_data.xlsx"
OUTPUT_ROOT = PROJECT_ROOT / "output"
CONFIG_FILE = PROJECT_ROOT / "config" / "model_config.json"
RANDOM_SEED = 20240601

DEFAULT_PARAMETERS = {
    "random_seed": RANDOM_SEED,
    "si": {"N": 10000, "beta": 0.01, "r": 10.0, "S0": 9999, "I0": 1,
           "days": 200, "dt": 0.1},
    "sir": {"N": 10000, "beta": 0.05, "gamma": 0.1, "S0": 9999, "I0": 1,
            "R0": 0, "days": 100, "dt": 0.1},
    "seir": {"N": 10000, "beta": 0.03, "sigma": 0.1, "gamma": 0.1,
             "contact_rate": 20.0, "S0": 9999, "E0": 0, "I0": 1, "R0": 0,
             "days": 180, "dt": 0.1, "latent_infectious": False,
             "latent_infectiousness": 0.5},
    "isolation": {"N": 1000000, "beta": 0.3, "sigma": 0.2, "gamma": 0.1,
                  "q": 1e-6, "deltaI": 0.13, "gammaI": 0.007,
                  "lambda_val": 0.05, "deltaH": 0.02, "alpha": 0.05,
                  "S0": 999999, "E0": 0, "I0": 1, "Sq0": 0, "Eq0": 0,
                  "H0": 0, "R0": 0, "days": 70, "dt": 0.1},
    "spatial": {"grid_size": 50, "num_individuals": 2500, "sigma": 2.0,
                "beta": 0.04, "transmission_distance": 4.0,
                "sigma_rate": 0.1, "gamma": 0.1, "v1": 0.2,
                "v2": 1.0 / 3.0, "isolation_duration": 14, "days": 100,
                "dt": 1.0, "initial_infected": 10},
    "data": {"population": 58500000, "latent_days": 7},
    "sensitivity": {"perturbation": 0.10},
}


def load_parameters(path=None):
    """Return the default parameters updated with the JSON file when present."""
    params = copy.deepcopy(DEFAULT_PARAMETERS)
    target = Path(path) if path else CONFIG_FILE
    if not target.is_file():
        return params
    try:
        with open(target, "r", encoding="utf-8") as handle:
            loaded = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        logger.warning("Could not read configuration %s (%s); using defaults", target, exc)
        return params
    if not isinstance(loaded, dict):
        logger.warning("Configuration %s is not a JSON object; using defaults", target)
        return params
    for key, value in loaded.items():
        if isinstance(value, dict) and isinstance(params.get(key), dict):
            params[key].update(value)
        else:
            params[key] = value
    return params


def write_default_parameters(path=None):
    """Write the default parameter set to a JSON file and return its path."""
    target = Path(path) if path else CONFIG_FILE
    target.parent.mkdir(parents=True, exist_ok=True)
    with open(target, "w", encoding="utf-8") as handle:
        json.dump(DEFAULT_PARAMETERS, handle, indent=2)
    return target
