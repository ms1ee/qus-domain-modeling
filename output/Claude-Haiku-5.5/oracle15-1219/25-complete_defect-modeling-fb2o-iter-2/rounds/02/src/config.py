"""Project paths, default model parameters, and JSON configuration helpers."""

from __future__ import annotations

import copy
import json
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"
RAW_DATA_FILE = DATA_DIR / "epidemic_data.xlsx"
CONFIG_DIR = PROJECT_ROOT / "config"
DEFAULT_OUTPUT_DIR = PROJECT_ROOT / "output"

# Total population used for converting Hubei cumulative counts into S/E/I/R.
HUBEI_POPULATION = 58_500_000


def default_model_configs() -> dict:
    """Return a fresh copy of the default parameter set taken from the PRD."""
    defaults = {
        "SI": {
            "N": 10000,
            "beta": 0.01,
            "r": 10.0,
            "S0": 9999,
            "I0": 1,
            "days": 200,
            "dt": 1.0,
        },
        "SIR": {
            "N": 10000,
            "beta": 0.05,
            "gamma": 0.1,
            "S0": 9999,
            "I0": 1,
            "R0": 0,
            "days": 100,
            "dt": 1.0,
        },
        "SEIR": {
            "N": 10000,
            "beta": 0.03,
            "sigma": 0.1,
            "gamma": 0.1,
            "S0": 9999,
            "E0": 0,
            "I0": 1,
            "R0": 0,
            "days": 160,
            "dt": 1.0,
            "epsilon": 0.0,
        },
        # Parameters not fixed by the PRD (lambda_val, deltaH, alpha, beta,
        # sigma, gamma) are documented assumptions chosen so that the
        # isolation effects are visible.
        "ISOLATION_SEIR": {
            "N": 10000,
            "beta": 0.3,
            "sigma": 0.1,
            "gamma": 0.1,
            "q": 0.000001,
            "deltaI": 0.13,
            "gammaI": 0.007,
            "lambda_val": 0.05,
            "deltaH": 0.02,
            "alpha": 0.05,
            "S0": 9999,
            "E0": 0,
            "I0": 1,
            "Sq0": 0,
            "Eq0": 0,
            "H0": 0,
            "R0": 0,
            "days": 70,
            "dt": 1.0,
        },
        "SPATIAL": {
            "grid_size": 50,
            "num_individuals": 2500,
            "sigma": 2.0,
            "beta": 0.04,
            "sigma_rate": 0.2,
            "gamma": 0.1,
            "v1": 1.0 / 5.0,
            "v2": 1.0 / 3.0,
            "isolation_duration": 14,
            "days": 160,
            "dt": 1.0,
            "initial_infected": 5,
        },
        "ESTIMATION": {
            "algorithm": "least_squares",
            "convergence_tolerance": 1e-8,
            "population": HUBEI_POPULATION,
            "incubation_days": 5,
        },
        "SENSITIVITY": {
            "perturbation": 0.1,
        },
    }
    return copy.deepcopy(defaults)


def ensure_output_dirs(output_root) -> dict:
    """Create the output directory tree and return the important paths."""
    root = Path(output_root)
    dirs = {
        "root": root,
        "images": root / "images",
        "frames": root / "images" / "spatial_spread_frames",
        "data": root / "data",
        "results": root / "results",
        "reports": root / "reports",
    }
    for path in dirs.values():
        path.mkdir(parents=True, exist_ok=True)
    return dirs


def load_json_config(path) -> dict:
    """Load a JSON configuration file; raise ValueError on any problem."""
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except OSError as exc:
        raise ValueError(f"cannot read configuration file {path}: {exc}") from exc
    except json.JSONDecodeError as exc:
        raise ValueError(f"invalid JSON in {path}: {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError(f"configuration file {path} must contain a JSON object")
    return data


def save_json_config(data: dict, path) -> Path:
    """Write a configuration dictionary as indented JSON."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    with open(target, "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2, ensure_ascii=False)
    return target


def merge_configs(defaults: dict, overrides: dict) -> dict:
    """Merge override values into the defaults (one level of nesting)."""
    for key, value in overrides.items():
        if isinstance(value, dict) and isinstance(defaults.get(key), dict):
            defaults[key].update(value)
        else:
            defaults[key] = value
    return defaults
