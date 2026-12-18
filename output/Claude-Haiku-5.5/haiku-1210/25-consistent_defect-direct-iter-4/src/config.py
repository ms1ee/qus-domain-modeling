"""Project configuration: default model parameters, paths and JSON helpers.

All default parameters listed in the PRD live here so that the models stay
free of project-specific paths and the whole study can be re-run from one place.
"""

import json
from pathlib import Path

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------
PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"
CONFIG_DIR = PROJECT_ROOT / "config"
OUTPUT_DIR = PROJECT_ROOT / "output"
IMAGES_DIR = OUTPUT_DIR / "images"
SPATIAL_FRAMES_DIR = IMAGES_DIR / "spatial_spread_frames"
DATA_OUT_DIR = OUTPUT_DIR / "data"
RESULTS_DIR = OUTPUT_DIR / "results"
REPORTS_DIR = OUTPUT_DIR / "reports"

EPIDEMIC_DATA_FILE = DATA_DIR / "epidemic_data.xlsx"

# ---------------------------------------------------------------------------
# General settings
# ---------------------------------------------------------------------------
HUBEI_POPULATION = 58_500_000   # approximate resident population of Hubei
LATENT_DAYS = 5                 # lag used to derive exposed individuals from data
RANDOM_SEED = 42

# ---------------------------------------------------------------------------
# Model parameters (PRD section 2)
# ---------------------------------------------------------------------------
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
}

ISOLATION_CONFIG = {
    "N": 58500000,
    "beta": 0.3,
    "sigma": 0.2,
    "gamma": 0.05,
    "q": 0.000001,
    "deltaI": 0.13,
    "gammaI": 0.007,
    "lambda_val": 0.05,
    "deltaH": 0.02,
    "alpha": 0.01,
    "E0": 0,
    "I0": 41,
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
    "transmission_threshold": 4.0,
    "initial_infected": 10,
    "days": 100,
    "dt": 1.0,
    "seed": RANDOM_SEED,
}


def save_json(path, data):
    """Write ``data`` to ``path`` as formatted JSON, creating parent folders."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2, ensure_ascii=False)
    return path


def load_json(path):
    """Read a JSON file and return the decoded object."""
    with Path(path).open("r", encoding="utf-8") as handle:
        return json.load(handle)


def export_default_configs(path):
    """Export all default parameter sets to one JSON configuration file."""
    payload = {
        "general": {
            "hubei_population": HUBEI_POPULATION,
            "latent_days": LATENT_DAYS,
            "random_seed": RANDOM_SEED,
        },
        "SI": SI_CONFIG,
        "SIR": SIR_CONFIG,
        "SEIR": SEIR_CONFIG,
        "isolation_SEIR": ISOLATION_CONFIG,
        "spatial_brownian": SPATIAL_CONFIG,
    }
    return save_json(path, payload)
