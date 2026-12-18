"""Project paths, default model parameters and JSON configuration handling."""

import copy
import json
import logging
from pathlib import Path

logger = logging.getLogger(__name__)

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"
RAW_DATA_FILE = DATA_DIR / "epidemic_data.xlsx"
OUTPUT_DIR = PROJECT_ROOT / "output"

DEFAULT_PARAMETERS = {
    "si": {
        "N": 10000,
        "beta": 0.01,
        "r": 10,
        "I0": 1,
        "days": 200,
        "dt": 1.0,
    },
    "sir": {
        "N": 10000,
        "beta": 0.05,
        "gamma": 0.1,
        "I0": 1,
        "R0": 0,
        "days": 100,
        "dt": 1.0,
    },
    "seir": {
        "N": 10000,
        "beta": 0.03,
        "sigma": 0.1,
        "gamma": 0.1,
        "r": 20,
        "E0": 0,
        "I0": 1,
        "R0": 0,
        "days": 180,
        "dt": 1.0,
        "latent_infectiousness": 0.0,
    },
    "isolation": {
        "N": 10000,
        "beta": 0.25,
        "sigma": 0.2,
        "gamma": 0.1,
        "q": 0.000001,
        "deltaI": 0.13,
        "gammaI": 0.007,
        "lambda_val": 0.05,
        "deltaH": 0.1,
        "alpha": 0.02,
        "E0": 0,
        "I0": 1,
        "Sq0": 0,
        "Eq0": 0,
        "H0": 0,
        "R0": 0,
        "days": 70,
        "dt": 1.0,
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
        "seed": 42,
        "snapshot_interval": 10,
    },
    "data": {
        "population": 58500000,
        "latent_days": 5.0,
    },
    "analysis": {
        "sensitivity_parameters": ["beta", "sigma", "gamma", "r"],
        "sensitivity_factors": [0.8, 0.9, 1.0, 1.1, 1.2],
        "latent_levels": [0.0, 0.5, 1.0],
    },
}


def get_default_parameters():
    """Return a deep copy of the default parameter dictionary."""
    return copy.deepcopy(DEFAULT_PARAMETERS)


def load_parameters(path=None):
    """Load parameters from a JSON file, merged over the defaults.

    If the file is missing or malformed, the defaults are returned and the
    problem is logged, so the program never crashes on configuration errors.
    """
    params = get_default_parameters()
    if path is None:
        return params

    path = Path(path)
    try:
        with path.open("r", encoding="utf-8") as handle:
            user = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        logger.error("Cannot read configuration %s (%s); using defaults.", path, exc)
        return params

    if not isinstance(user, dict):
        logger.error("Configuration %s must contain a JSON object; using defaults.", path)
        return params

    for section, values in user.items():
        if isinstance(values, dict):
            params.setdefault(section, {}).update(values)
        else:
            logger.warning("Ignoring non-object configuration section '%s'.", section)
    return params


def save_parameters(params, path):
    """Write the parameter dictionary to a JSON file."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        json.dump(params, handle, indent=2)
    return str(path)


def build_output_paths(output_root=None):
    """Create the output directory tree and return the important paths."""
    root = Path(output_root) if output_root else OUTPUT_DIR
    paths = {
        "root": root,
        "images": root / "images",
        "frames": root / "images" / "spatial_spread_frames",
        "data": root / "data",
        "results": root / "results",
        "reports": root / "reports",
        "config": root / "config",
    }
    for path in paths.values():
        path.mkdir(parents=True, exist_ok=True)
    return paths
