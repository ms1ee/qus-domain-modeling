"""Project paths and default parameter sets used by the main program.

Models keep their own defaults so that they can be imported and tested
independently; the values here reproduce the PRD parameter settings.
"""

import json
from pathlib import Path

import numpy as np

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"
EXCEL_DATA_PATH = DATA_DIR / "epidemic_data.xlsx"
CONFIG_DIR = PROJECT_ROOT / "config"
OUTPUT_DIR = PROJECT_ROOT / "output"
IMAGES_DIR = OUTPUT_DIR / "images"
SPATIAL_FRAMES_DIR = IMAGES_DIR / "spatial_spread_frames"
PROCESSED_DIR = OUTPUT_DIR / "data"
RESULTS_DIR = OUTPUT_DIR / "results"
REPORTS_DIR = OUTPUT_DIR / "reports"

HUBEI_POPULATION = 58_500_000
LATENT_DAYS_FOR_EXPOSED_PROXY = 5

SI_CONFIG = {
    "N": 10000,
    "beta": 0.01,
    "r": 10,
    "S0": 9999,
    "I0": 1,
    "days": 200,
    "dt": 1.0,
}

SIR_CONFIG = {
    "N": 10000,
    "beta": 0.05,
    "gamma": 0.1,
    "S0": 9999,
    "I0": 1,
    "R0": 0,
    "days": 100,
    "dt": 1.0,
}

SEIR_CONFIG = {
    "N": 10000,
    "beta": 0.03,
    "sigma": 0.1,
    "gamma": 0.1,
    "r": 20,
    "S0": 9999,
    "E0": 0,
    "I0": 1,
    "R0": 0,
    "days": 160,
    "dt": 1.0,
    "e_infectiousness": 0.0,
}

ISOLATION_CONFIG = {
    "N": 1000000,
    "beta": 0.25,
    "sigma": 0.2,
    "gamma": 0.1,
    "q": 0.000001,
    "deltaI": 0.13,
    "gammaI": 0.007,
    "lambda_val": 0.05,
    "deltaH": 0.02,
    "alpha": 0.01,
    "S0": 999940,
    "E0": 50,
    "I0": 10,
    "Sq0": 0,
    "Eq0": 0,
    "H0": 0,
    "R0": 0,
    "days": 70,
    "dt": 0.1,
}

SPATIAL_CONFIG = {
    "grid_size": 50,
    "num_individuals": 2500,
    "sigma": 2.0,
    "beta": 0.04,
    "sigma_rate": 0.1,
    "gamma": 0.1,
    "v1": 1.0 / 5.0,
    "v2": 1.0 / 3.0,
    "isolation_duration": 14,
    "days": 100,
    "dt": 1.0,
    "initial_infected": 10,
    "distance_threshold": 4.0,
    "seed": 42,
}


def all_configs():
    """Return every parameter set as one dictionary (for the JSON config file)."""
    return {
        "SI": SI_CONFIG,
        "SIR": SIR_CONFIG,
        "SEIR": SEIR_CONFIG,
        "isolation_SEIR": ISOLATION_CONFIG,
        "spatial_brownian": SPATIAL_CONFIG,
        "hubei_population": HUBEI_POPULATION,
        "latent_days_for_exposed_proxy": LATENT_DAYS_FOR_EXPOSED_PROXY,
    }


def ensure_output_dirs():
    """Create every output and configuration directory if it does not exist."""
    for directory in (CONFIG_DIR, IMAGES_DIR, SPATIAL_FRAMES_DIR, PROCESSED_DIR,
                      RESULTS_DIR, REPORTS_DIR):
        directory.mkdir(parents=True, exist_ok=True)


def _json_default(obj):
    """Convert numpy and path objects into JSON-serialisable values."""
    if isinstance(obj, np.generic):
        return obj.item()
    if isinstance(obj, Path):
        return str(obj)
    raise TypeError("Object of type {} is not JSON serialisable".format(type(obj)))


def save_json(data, path):
    """Write ``data`` to ``path`` as indented UTF-8 JSON."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2, ensure_ascii=False, default=_json_default)
    return path


def load_json(path):
    """Load and return a JSON document from ``path``."""
    with Path(path).open("r", encoding="utf-8") as handle:
        return json.load(handle)
