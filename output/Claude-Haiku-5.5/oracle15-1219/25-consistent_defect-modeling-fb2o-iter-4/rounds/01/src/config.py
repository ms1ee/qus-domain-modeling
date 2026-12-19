"""Default configurations and JSON persistence for all modules."""

import copy
import json
import os

from models.isolation_seir_model import DEFAULT_CONFIG as ISOLATION_DEFAULTS
from models.parameters import ModelParameters
from models.si_model import DEFAULT_CONFIG as SI_DEFAULTS
from models.sir_model import DEFAULT_CONFIG as SIR_DEFAULTS
from models.spatial_brownian_model import DEFAULT_CONFIG as SPATIAL_DEFAULTS


def default_configs():
    """Return all default configuration dictionaries as a new, independent copy."""
    params = ModelParameters()
    isolation = copy.deepcopy(ISOLATION_DEFAULTS)
    isolation.update(params.to_isolation_config())
    return {
        "si": copy.deepcopy(SI_DEFAULTS),
        "sir": copy.deepcopy(SIR_DEFAULTS),
        "seir": params.to_seir_config(),
        "isolation": isolation,
        "spatial": copy.deepcopy(SPATIAL_DEFAULTS),
        "estimation": {"method": "least_squares", "max_iterations": 500,
                       "tolerance": 1e-10, "latent_days": 5},
        "sensitivity": {"parameters": ["beta", "gamma", "sigma", "contact_rate"],
                        "perturbations": [-0.2, -0.1, 0.0, 0.1, 0.2]},
    }


def save_configs(path, configs):
    """Write configuration dictionaries to a JSON file."""
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(configs, handle, indent=2, default=str, ensure_ascii=False)
    return path


def load_configs(path):
    """Read configuration dictionaries from a JSON file."""
    with open(path, "r", encoding="utf-8") as handle:
        return json.load(handle)
