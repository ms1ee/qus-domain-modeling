"""Central configuration for the epidemic modelling project.

Holds the default parameter values taken from the PRD, filesystem locations
and a helper that persists all configurations as a JSON file.
"""

import json
from pathlib import Path

# ---------------------------------------------------------------------------
# Filesystem layout
# ---------------------------------------------------------------------------
PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"
RAW_DATA_FILE = DATA_DIR / "epidemic_data.xlsx"
RAW_CSV_FILE = DATA_DIR / "epidemic_data_raw.csv"
CONFIG_DIR = PROJECT_ROOT / "config"
CONFIG_JSON_FILE = CONFIG_DIR / "model_parameters.json"

OUTPUT_DIR = PROJECT_ROOT / "output"
IMAGES_DIR = OUTPUT_DIR / "images"
SPATIAL_FRAMES_DIR = IMAGES_DIR / "spatial_spread_frames"
PROCESSED_DATA_DIR = OUTPUT_DIR / "data"
RESULTS_DIR = OUTPUT_DIR / "results"
REPORTS_DIR = OUTPUT_DIR / "reports"

# ---------------------------------------------------------------------------
# General constants
# ---------------------------------------------------------------------------
HUBEI_POPULATION = 58_500_000
INCUBATION_WINDOW_DAYS = 5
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
    "latent_infectiousness": 0.0,
}

ISOLATION_SEIR_CONFIG = {
    "N": 10000,
    "beta": 0.4,
    "sigma": 0.2,
    "gamma": 0.1,
    "q": 0.000001,
    "deltaI": 0.13,
    "gammaI": 0.007,
    "lambda_val": 0.05,
    "deltaH": 0.05,
    "alpha": 0.05,
    "S0": 9990,
    "E0": 0,
    "I0": 10,
    "Sq0": 0,
    "Eq0": 0,
    "H0": 0,
    "R0": 0,
    "days": 70,
    "dt": 1.0,
}

SPATIAL_CONFIG = {
    "grid_size": 50,
    "num_individuals": 2500,
    "sigma": 2.0,
    "beta": 0.04,
    "sigma_rate": 0.2,
    "gamma": 0.1,
    "v1": 1.0 / 5.0,
    "v2": 1.0 / 3.0,
    "isolation_duration": 14,
    "days": 100,
    "dt": 1.0,
    "initial_infected": 10,
    "distance_threshold": 4.0,
    "seed": RANDOM_SEED,
}


def get_all_configs():
    """Return every model configuration as a plain dictionary."""
    return {
        "SI": dict(SI_CONFIG),
        "SIR": dict(SIR_CONFIG),
        "SEIR": dict(SEIR_CONFIG),
        "ISOLATION_SEIR": dict(ISOLATION_SEIR_CONFIG),
        "SPATIAL_BROWNIAN": dict(SPATIAL_CONFIG),
        "HUBEI_POPULATION": HUBEI_POPULATION,
        "INCUBATION_WINDOW_DAYS": INCUBATION_WINDOW_DAYS,
        "RANDOM_SEED": RANDOM_SEED,
    }


def save_config_json(path=CONFIG_JSON_FILE):
    """Write all configurations to a JSON file and return its path."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(get_all_configs(), handle, indent=2)
    return path
