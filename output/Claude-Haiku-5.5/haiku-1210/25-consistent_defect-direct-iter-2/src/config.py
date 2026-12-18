"""Project paths and default parameter sets taken from the PRD.

All paths are resolved relative to the project root (the directory that
contains ``src/``), so the program can be started from any working directory.
"""

import json
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent

DATA_DIR = PROJECT_ROOT / "data"
RAW_DATA_FILE = DATA_DIR / "epidemic_data.xlsx"
CONFIG_DIR = PROJECT_ROOT / "config"

OUTPUT_DIR = PROJECT_ROOT / "output"
IMAGES_DIR = OUTPUT_DIR / "images"
SPATIAL_FRAMES_DIR = IMAGES_DIR / "spatial_spread_frames"
PROCESSED_DATA_DIR = OUTPUT_DIR / "data"
RAW_CSV_FILE = PROCESSED_DATA_DIR / "raw_epidemic_data.csv"
RESULTS_DIR = OUTPUT_DIR / "results"
REPORTS_DIR = OUTPUT_DIR / "reports"

# Hubei Province population used to convert case counts into S/E/I/R compartments.
HUBEI_POPULATION = 58_500_000
# Exposed individuals are approximated as cases confirmed within this many days.
INCUBATION_LOOKAHEAD_DAYS = 5
RANDOM_SEED = 42

SI_CONFIG = {
    "N": 10000,
    "beta": 0.01,
    "r": 10,
    "S0": 9999,
    "I0": 1,
    "days": 200,
    "dt": 0.1,
}

SIR_CONFIG = {
    "N": 10000,
    "beta": 0.05,
    "gamma": 0.1,
    "S0": 9999,
    "I0": 1,
    "R0": 0,
    "days": 100,
    "dt": 0.1,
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
    "dt": 0.1,
    "exposed_infectiousness": 0.0,
}

ISOLATION_CONFIG = {
    "N": 10000,
    "beta": 0.3,
    "sigma": 0.2,
    "gamma": 0.1,
    "q": 0.000001,
    "deltaI": 0.13,
    "gammaI": 0.007,
    "lambda_val": 0.05,
    "deltaH": 0.1,
    "alpha": 0.05,
    "S0": 9989,
    "E0": 0,
    "I0": 10,
    "Sq0": 0,
    "Eq0": 0,
    "H0": 1,
    "R0": 0,
    "days": 70,
    "dt": 0.1,
}

# Settings that switch off all isolation measures (used as the "before isolation" baseline).
ISOLATION_BASELINE_OVERRIDES = {"q": 0.0, "lambda_val": 0.0, "alpha": 0.0}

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
    "days": 200,
    "dt": 1.0,
    "initial_infected": 10,
    "distance_threshold": 4.0,
    "frame_interval": 20,
    "seed": RANDOM_SEED,
}

SPATIAL_STRATEGIES = {
    "no_isolation": {"v1": 0.0, "v2": 0.0},
    "exposed_isolation": {"v1": 1.0 / 5.0, "v2": 0.0},
    "infectious_isolation": {"v1": 0.0, "v2": 1.0 / 3.0},
    "combined_isolation": {"v1": 1.0 / 5.0, "v2": 1.0 / 3.0},
}


def ensure_directories():
    """Create every output and configuration directory used by the program."""
    for folder in (
        DATA_DIR,
        CONFIG_DIR,
        IMAGES_DIR,
        SPATIAL_FRAMES_DIR,
        PROCESSED_DATA_DIR,
        RESULTS_DIR,
        REPORTS_DIR,
    ):
        folder.mkdir(parents=True, exist_ok=True)


def save_json(data, path):
    """Write a dictionary to a JSON file, creating parent folders when needed."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2, default=str)
    return path


def load_json(path):
    """Read a JSON configuration file and return its content as a dictionary."""
    with Path(path).open("r", encoding="utf-8") as handle:
        return json.load(handle)


def save_default_configs():
    """Store all parameter sets as a JSON configuration file for reproducibility."""
    payload = {
        "SI": SI_CONFIG,
        "SIR": SIR_CONFIG,
        "SEIR": SEIR_CONFIG,
        "isolation_SEIR": ISOLATION_CONFIG,
        "isolation_baseline_overrides": ISOLATION_BASELINE_OVERRIDES,
        "spatial": SPATIAL_CONFIG,
        "spatial_strategies": SPATIAL_STRATEGIES,
        "hubei_population": HUBEI_POPULATION,
        "incubation_lookahead_days": INCUBATION_LOOKAHEAD_DAYS,
    }
    return save_json(payload, CONFIG_DIR / "model_parameters.json")
