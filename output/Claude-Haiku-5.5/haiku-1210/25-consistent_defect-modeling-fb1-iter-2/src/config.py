"""Project paths, default model parameters and JSON configuration helpers.

All modules obtain their default parameter values from DEFAULT_PARAMS so that
the PRD values live in one place and can be overridden by a JSON file.
"""

import copy
import json
import os
from collections.abc import Mapping

PROJECT_ROOT = os.path.abspath(
    os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir)
)

# Input data locations
DATA_DIR = os.path.join(PROJECT_ROOT, "data")
RAW_EXCEL_PATH = os.path.join(DATA_DIR, "epidemic_data.xlsx")
RAW_CSV_PATH = os.path.join(DATA_DIR, "epidemic_data_raw.csv")

# Configuration and output locations (see PRD section 5.5)
CONFIG_DIR = os.path.join(PROJECT_ROOT, "config")
OUTPUT_DIR = os.path.join(PROJECT_ROOT, "output")
IMAGES_DIR = os.path.join(OUTPUT_DIR, "images")
SPATIAL_FRAMES_DIR = os.path.join(IMAGES_DIR, "spatial_spread_frames")
PROCESSED_DIR = os.path.join(OUTPUT_DIR, "data")
RESULTS_DIR = os.path.join(OUTPUT_DIR, "results")
REPORTS_DIR = os.path.join(OUTPUT_DIR, "reports")

# Hubei Province population used to convert cumulative counts to S, E, I, R.
HUBEI_POPULATION = 58_500_000

# Initial compartments other than S0; S0 is derived from N and these when a
# caller supplies N without S0.
OTHER_INITIAL_KEYS = ("E0", "I0", "R0", "Sq0", "Eq0", "H0")

DEFAULT_PARAMS = {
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
        "r": 20.0,
        "S0": 9999,
        "E0": 0,
        "I0": 1,
        "R0": 0,
        "days": 160,
        "dt": 1.0,
        "epsilon": 0.0,  # infectiousness of exposed individuals (0 = not infectious)
    },
    "ISOLATION_SEIR": {
        "N": 10000,
        "beta": 0.03,
        "sigma": 0.1,
        "gamma": 0.1,
        "q": 0.000001,
        "deltaI": 0.13,
        "gammaI": 0.007,
        "lambda_val": 0.05,
        "deltaH": 0.02,
        "alpha": 0.05,
        "S0": 9990,
        "E0": 5,
        "I0": 5,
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
        "distance_threshold": 4.0,
        "sigma_rate": 0.2,
        "gamma": 0.1,
        "v1": 0.2,
        "v2": 1.0 / 3.0,
        "isolation_duration": 14,
        "days": 120,
        "dt": 1.0,
        "initial_infected": 10,
    },
    "ESTIMATION": {
        "algorithm": "least_squares",
        "max_iterations": 500,
    },
}


def merge_config(defaults, config=None):
    """Return a new dictionary with ``config`` values overriding ``defaults``.

    If the caller supplies N but not S0, S0 is derived as N minus the other
    initial compartments (using their supplied or default values), so that a
    custom population remains consistent.  Raises TypeError when ``config`` is
    neither None nor a mapping.
    """
    merged = copy.deepcopy(defaults)
    if config is None:
        return merged
    if not isinstance(config, Mapping):
        raise TypeError(
            "configuration must be a mapping (dict), got " + type(config).__name__
        )
    merged.update(config)
    if "N" in config and "S0" not in config and "S0" in defaults:
        others = sum(
            float(merged[key]) for key in OTHER_INITIAL_KEYS if key in merged
        )
        derived = float(merged["N"]) - others
        merged["S0"] = int(round(derived)) if float(derived).is_integer() or abs(derived - round(derived)) < 1e-9 else derived
    return merged


def ensure_dir(path):
    """Create a directory (and parents) if needed and return its path."""
    os.makedirs(path, exist_ok=True)
    return path


def ensure_output_dirs():
    """Create every output directory described in PRD section 5.5."""
    for directory in (
        CONFIG_DIR,
        DATA_DIR,
        IMAGES_DIR,
        SPATIAL_FRAMES_DIR,
        PROCESSED_DIR,
        RESULTS_DIR,
        REPORTS_DIR,
    ):
        ensure_dir(directory)


def load_json(path):
    """Load a JSON file, converting I/O and syntax errors into ValueError."""
    try:
        with open(path, "r", encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"cannot read JSON configuration '{path}': {exc}") from exc


def save_json(data, path):
    """Write ``data`` as pretty-printed JSON, creating the folder if needed."""
    ensure_dir(os.path.dirname(os.path.abspath(path)))
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2, ensure_ascii=False)
    return path


def save_default_configs(path):
    """Persist the default model parameters as a JSON configuration file."""
    return save_json(DEFAULT_PARAMS, path)


def load_config_overrides(path):
    """Load a JSON file of per-model overrides and apply them to DEFAULT_PARAMS.

    The JSON structure is ``{"SIR": {"beta": 0.06}, ...}``.  Unknown sections
    raise ValueError so that typos are reported instead of silently ignored.
    """
    data = load_json(path)
    if not isinstance(data, dict):
        raise ValueError("configuration file must contain a JSON object")
    for section, values in data.items():
        if section not in DEFAULT_PARAMS:
            raise ValueError(f"unknown configuration section '{section}'")
        if not isinstance(values, dict):
            raise ValueError(f"configuration section '{section}' must be an object")
        DEFAULT_PARAMS[section].update(values)
    return data
