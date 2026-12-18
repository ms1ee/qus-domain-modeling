"""Project paths, default model parameters and JSON configuration helpers."""

import copy
import json
import os
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_INPUT_FILE = PROJECT_ROOT / "data" / "epidemic_data.xlsx"
DEFAULT_OUTPUT_ROOT = PROJECT_ROOT / "output"
DEFAULT_CONFIG_FILE = PROJECT_ROOT / "config" / "model_parameters.json"

DEFAULT_PARAMETERS = {
    "random_seed": 42,
    "si": {
        "N": 10000, "beta": 0.01, "r": 10, "S0": 9999, "I0": 1,
        "days": 200, "dt": 1.0,
    },
    "sir": {
        "N": 10000, "beta": 0.05, "gamma": 0.1, "S0": None, "I0": 1, "R0": 0,
        "days": 100, "dt": 1.0,
    },
    "seir": {
        "N": 10000, "beta": 0.03, "sigma": 0.1, "gamma": 0.1, "S0": 9999,
        "E0": 0, "I0": 1, "R0": 0, "days": 160, "dt": 1.0,
    },
    "isolation": {
        "N": 10000, "beta": 0.3, "sigma": 0.2, "gamma": 0.1, "q": 1e-6,
        "deltaI": 0.13, "gammaI": 0.007, "lambda_val": 0.05, "deltaH": 0.05,
        "alpha": 0.02, "S0": 9999, "E0": 0, "I0": 1, "Sq0": 0, "Eq0": 0,
        "H0": 0, "R0": 0, "days": 70, "dt": 1.0,
    },
    "spatial": {
        "grid_size": 50, "num_individuals": 2500, "sigma": 2.0, "beta": 0.04,
        "sigma_rate": 0.2, "gamma": 0.1, "v1": 0.2, "v2": 0.3333333333,
        "isolation_duration": 14, "days": 100, "dt": 1.0, "initial_infected": 10,
        "contact_range": 2.0, "seed": 42, "frame_interval": 5,
    },
    "data": {"population": 58500000, "latent_days": 5},
    "sensitivity": {"parameters": ["beta", "sigma", "gamma"], "base_beta": 0.3},
    "latent": {"latent_factor": 0.5, "beta_values": [0.03, 0.3]},
}


def build_output_layout(root):
    """Return the paths of the output directory tree (see PRD section 5.5)."""
    root = Path(root)
    return {
        "root": root,
        "images": root / "images",
        "frames": root / "images" / "spatial_spread_frames",
        "data": root / "data",
        "results": root / "results",
        "reports": root / "reports",
        "config": PROJECT_ROOT / "config",
    }


def create_output_layout(root):
    """Create every output directory and return the layout dictionary."""
    layout = build_output_layout(root)
    for key in ("images", "frames", "data", "results", "reports"):
        os.makedirs(layout[key], exist_ok=True)
    return layout


def _deep_update(base, extra):
    """Recursively merge ``extra`` into ``base`` and return ``base``."""
    for key, value in extra.items():
        if isinstance(value, dict) and isinstance(base.get(key), dict):
            _deep_update(base[key], value)
        else:
            base[key] = value
    return base


def load_parameters(path=None):
    """Return the default parameters updated by the JSON file at ``path`` if it exists."""
    params = copy.deepcopy(DEFAULT_PARAMETERS)
    if path is None or not os.path.isfile(path):
        return params
    with open(path, encoding="utf-8") as handle:
        user = json.load(handle)
    if not isinstance(user, dict):
        raise ValueError(f"configuration file {path} must contain a JSON object")
    return _deep_update(params, user)


def save_parameters(params, path):
    """Write the parameter dictionary as formatted JSON."""
    directory = os.path.dirname(str(path))
    if directory:
        os.makedirs(directory, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(params, handle, indent=2, ensure_ascii=False)
        handle.write("\n")
