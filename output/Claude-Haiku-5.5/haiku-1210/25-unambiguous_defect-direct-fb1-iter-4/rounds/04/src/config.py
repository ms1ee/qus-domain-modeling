"""Default parameters, JSON configuration handling and output directory setup."""

import copy
import json
import logging
from pathlib import Path

logger = logging.getLogger(__name__)

SRC_DIR = Path(__file__).resolve().parent
ROOT_DIR = SRC_DIR.parent

DEFAULT_CONFIG = {
    "output_dir": "output",
    "si": {
        "N": 10000, "beta": 0.01, "r": 10, "S0": 9999, "I0": 1,
        "days": 200, "dt": 0.1,
    },
    "sir": {
        "N": 10000, "beta": 0.05, "gamma": 0.1, "S0": 9999, "I0": 1,
        "R0": 0, "days": 100, "dt": 0.1,
    },
    "seir": {
        "N": 10000, "beta": 0.03, "sigma": 0.1, "gamma": 0.1, "r": 20,
        "S0": 9999, "E0": 0, "I0": 1, "R0": 0, "days": 180, "dt": 0.1,
        "latent_infectiousness": 0.0,
    },
    "isolation": {
        "N": 10000, "beta": 0.4, "sigma": 0.2, "gamma": 0.1, "q": 1e-6,
        "deltaI": 0.13, "gammaI": 0.007, "lambda_val": 0.05, "deltaH": 0.02,
        "alpha": 0.05, "S0": 9990, "E0": 0, "I0": 10, "Sq0": 0, "Eq0": 0,
        "H0": 0, "R0": 0, "days": 70, "dt": 0.1,
    },
    "spatial": {
        "grid_size": 50, "num_individuals": 2500, "sigma": 2.0, "beta": 0.04,
        "sigma_rate": 0.2, "gamma": 0.1, "v1": 0.2, "v2": 1.0 / 3.0,
        "isolation_duration": 14, "days": 100, "dt": 1.0, "initial_infected": 10,
        "transmission_distance": 4.0, "seed": 42, "frame_interval": 5,
    },
    "data": {
        "path": "data/epidemic_data.xlsx",
        "population": 58500000,
        "latent_window": 5,
        "train_fraction": 0.7,
    },
    "sensitivity": {
        "relative_changes": [-0.2, -0.1, 0.1, 0.2],
    },
}

REQUIRED_SECTIONS = ("si", "sir", "seir", "isolation", "spatial", "data", "sensitivity")


def resolve_path(path):
    """Return an absolute path; relative paths are interpreted relative to the project root."""
    candidate = Path(path)
    return candidate if candidate.is_absolute() else ROOT_DIR / candidate


def _deep_update(base, override):
    """Recursively merge ``override`` into ``base`` (in place)."""
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(base.get(key), dict):
            _deep_update(base[key], value)
        else:
            base[key] = value
    return base


def validate_config(config):
    """Perform sanity checks on a configuration dictionary; raise ValueError on failure."""
    for section in REQUIRED_SECTIONS:
        if not isinstance(config.get(section), dict):
            raise ValueError(f"configuration section '{section}' must be an object")
    data_cfg = config["data"]
    fraction = data_cfg.get("train_fraction", 0.7)
    if not isinstance(fraction, (int, float)) or not 0.0 < fraction < 1.0:
        raise ValueError("data.train_fraction must lie strictly between 0 and 1")
    population = data_cfg.get("population", 1)
    if not isinstance(population, (int, float)) or population <= 0:
        raise ValueError("data.population must be a positive number")
    changes = config["sensitivity"].get("relative_changes", [])
    if any((not isinstance(c, (int, float))) or c <= -1.0 for c in changes):
        raise ValueError("sensitivity.relative_changes must be numbers greater than -1")
    spatial = config["spatial"]
    for key in ("v1", "v2"):
        if spatial.get(key, 0) < 0:
            raise ValueError(f"spatial.{key} must be non-negative")
    return config


def load_config(path=None):
    """Load configuration: defaults overridden by an optional JSON file."""
    config = copy.deepcopy(DEFAULT_CONFIG)
    if path is None:
        return validate_config(config)
    path = Path(path)
    try:
        with open(path, "r", encoding="utf-8") as handle:
            user_config = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"cannot read configuration file {path}: {exc}") from exc
    if not isinstance(user_config, dict):
        raise ValueError("configuration file must contain a JSON object")
    _deep_update(config, user_config)
    logger.info("Loaded configuration from %s", path)
    return validate_config(config)


def save_config(config, path):
    """Write a configuration dictionary as JSON and return the path."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(config, handle, indent=2, ensure_ascii=False)
    return path


def ensure_output_dirs(output_dir):
    """Create the output folder structure of the PRD and return a dict of paths."""
    root = resolve_path(output_dir)
    dirs = {
        "root": root,
        "images": root / "images",
        "frames": root / "images" / "spatial_spread_frames",
        "data": root / "data",
        "results": root / "results",
        "reports": root / "reports",
    }
    for directory in dirs.values():
        directory.mkdir(parents=True, exist_ok=True)
    return dirs
