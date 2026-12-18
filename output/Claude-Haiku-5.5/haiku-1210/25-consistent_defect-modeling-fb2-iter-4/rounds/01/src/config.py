"""Project paths, default parameter sets and output-directory helpers."""
from __future__ import annotations

import copy
from pathlib import Path

SRC_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = SRC_DIR.parent

DATA_DIR = PROJECT_ROOT / "data"
EXCEL_DATA_PATH = DATA_DIR / "epidemic_data.xlsx"
CONFIG_DIR = PROJECT_ROOT / "config"
OUTPUT_DIR = PROJECT_ROOT / "output"
IMAGES_DIR = OUTPUT_DIR / "images"
SPATIAL_FRAMES_DIR = IMAGES_DIR / "spatial_spread_frames"
PROCESSED_DATA_DIR = OUTPUT_DIR / "data"
RESULTS_DIR = OUTPUT_DIR / "results"
REPORTS_DIR = OUTPUT_DIR / "reports"

# Approximate resident population of Hubei Province used to normalise real data.
HUBEI_POPULATION = 58_500_000
RANDOM_SEED = 42

# Classic models (PRD 2.1)
SI_CONFIG = {
    "N": 10000, "beta": 0.01, "r": 10, "S0": 9999, "I0": 1, "days": 200, "dt": 1.0,
}
SIR_CONFIG = {
    "N": 10000, "beta": 0.05, "gamma": 0.1, "S0": 9999, "I0": 1, "R0": 0,
    "days": 100, "dt": 0.1,
}
SEIR_CONFIG = {
    "N": 10000, "beta": 0.03, "sigma": 0.1, "gamma": 0.1, "r": 20,
    "S0": 9999, "E0": 0, "I0": 1, "R0": 0, "days": 160, "dt": 0.1,
    "latent_infectivity": 0.0,
}

# Seven-compartment isolation model (PRD 2.3)
ISOLATION_CONFIG = {
    "N": 10000, "beta": 0.5, "sigma": 0.2, "gamma": 0.05,
    "q": 0.000001, "deltaI": 0.13, "gammaI": 0.007,
    "lambda_val": 0.05, "deltaH": 0.02, "alpha": 0.05,
    "S0": 9990, "E0": 5, "I0": 5, "Sq0": 0, "Eq0": 0, "H0": 0, "R0": 0,
    "days": 70, "dt": 0.1,
}

# Spatial Brownian model (PRD 2.4)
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
    "initial_infected": 5,
    "transmission_distance": 4.0,
    "seed": RANDOM_SEED,
    "frame_interval": 5,
}


def get_all_parameters() -> dict:
    """Return all default parameter sets as a JSON-serialisable dictionary."""
    return copy.deepcopy({
        "si": SI_CONFIG,
        "sir": SIR_CONFIG,
        "seir": SEIR_CONFIG,
        "isolation_seir": ISOLATION_CONFIG,
        "spatial_brownian": SPATIAL_CONFIG,
        "hubei_population": HUBEI_POPULATION,
        "random_seed": RANDOM_SEED,
    })


def ensure_output_dirs() -> None:
    """Create every output and configuration directory if it does not exist."""
    for directory in (
        CONFIG_DIR,
        IMAGES_DIR,
        SPATIAL_FRAMES_DIR,
        PROCESSED_DATA_DIR,
        RESULTS_DIR,
        REPORTS_DIR,
    ):
        directory.mkdir(parents=True, exist_ok=True)
