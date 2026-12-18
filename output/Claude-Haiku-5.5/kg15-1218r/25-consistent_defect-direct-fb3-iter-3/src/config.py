"""Project paths, PRD default parameter sets and small helpers.

All parameter sets follow the values given in the PRD. Paths are resolved
relative to the project root so the program can be started from any folder.
"""

import json
from pathlib import Path

SRC_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = SRC_DIR.parent

DATA_DIR = PROJECT_ROOT / "data"
EPIDEMIC_DATA_PATH = DATA_DIR / "epidemic_data.xlsx"

OUTPUT_DIR = PROJECT_ROOT / "output"
IMAGES_DIR = OUTPUT_DIR / "images"
FRAMES_DIR = IMAGES_DIR / "spatial_spread_frames"
DATA_OUT_DIR = OUTPUT_DIR / "data"
RESULTS_DIR = OUTPUT_DIR / "results"
REPORTS_DIR = OUTPUT_DIR / "reports"

# Population of Hubei Province used to convert case counts into compartments.
HUBEI_POPULATION = 58_500_000
# Mean latent period (days) used to approximate exposed individuals from data.
LATENCY_DAYS = 5

SI_CONFIG = {
    "N": 10000, "beta": 0.01, "r": 10, "I0": 1, "days": 200, "dt": 1.0,
}

SIR_CONFIG = {
    "N": 10000, "beta": 0.05, "gamma": 0.1, "I0": 1, "R0": 0,
    "days": 100, "dt": 1.0,
}

SEIR_CONFIG = {
    "N": 10000, "beta": 0.03, "sigma": 0.1, "gamma": 0.1, "r": 20,
    "E0": 0, "I0": 1, "R0": 0, "days": 160, "dt": 1.0,
    "latent_infectiousness": 0.0,
}

ISOLATION_CONFIG = {
    "N": 10000, "beta": 0.3, "sigma": 0.2, "gamma": 0.1, "q": 1e-6,
    "deltaI": 0.13, "gammaI": 0.007, "lambda_val": 0.0, "deltaH": 0.05,
    "alpha": 0.1, "E0": 0, "I0": 1, "Sq0": 0, "Eq0": 0, "H0": 0, "R0": 0,
    "days": 70, "dt": 1.0,
}

SPATIAL_CONFIG = {
    "grid_size": 50, "num_individuals": 2500, "sigma": 2.0, "beta": 0.04,
    "sigma_rate": 0.2, "gamma": 0.1, "v1": 1 / 5, "v2": 1 / 3,
    "isolation_duration": 14, "days": 120, "dt": 1.0, "initial_infected": 10,
    "transmission_distance": 4.0, "seed": 42,
}


def ensure_output_dirs():
    """Create every output directory used by the program."""
    for directory in (OUTPUT_DIR, IMAGES_DIR, FRAMES_DIR, DATA_OUT_DIR,
                      RESULTS_DIR, REPORTS_DIR):
        directory.mkdir(parents=True, exist_ok=True)


def save_json(data, path):
    """Write a dictionary as indented JSON (configuration files)."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2, default=str)
    return str(path)
