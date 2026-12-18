"""Project paths, default model parameters and JSON configuration helpers."""

import json
import logging
import os

logger = logging.getLogger(__name__)

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(PROJECT_ROOT, "data")
CONFIG_DIR = os.path.join(PROJECT_ROOT, "config")
OUTPUT_DIR = os.path.join(PROJECT_ROOT, "output")
IMAGES_DIR = os.path.join(OUTPUT_DIR, "images")
SPATIAL_FRAMES_DIR = os.path.join(IMAGES_DIR, "spatial_spread_frames")
OUTPUT_DATA_DIR = os.path.join(OUTPUT_DIR, "data")
RESULTS_DIR = os.path.join(OUTPUT_DIR, "results")
REPORTS_DIR = os.path.join(OUTPUT_DIR, "reports")
EPIDEMIC_DATA_PATH = os.path.join(DATA_DIR, "epidemic_data.xlsx")

# Hubei Province population used to convert cumulative counts into S, I, R.
HUBEI_POPULATION = 58_500_000

SI_CONFIG = {
    "N": 10000, "beta": 0.01, "r": 10, "S0": 9999, "I0": 1, "days": 200, "dt": 1,
}

SIR_CONFIG = {
    "N": 10000, "beta": 0.05, "gamma": 0.1, "S0": 9999, "I0": 1, "R0": 0,
    "days": 100, "dt": 1,
}

SEIR_CONFIG = {
    "N": 10000, "beta": 0.03, "sigma": 0.1, "gamma": 0.1, "r": 20,
    "S0": 9999, "E0": 0, "I0": 1, "R0": 0, "days": 160, "dt": 1,
    "latent_infectivity": 0.0,
}

# gamma: hospital recovery (H -> R); gammaI: recovery of infectious cases (I -> R).
ISOLATION_CONFIG = {
    "N": 10000, "beta": 0.4, "sigma": 0.2, "gamma": 0.1, "q": 1e-6,
    "deltaI": 0.13, "gammaI": 0.007, "lambda_val": 0.01, "deltaH": 0.02,
    "alpha": 0.05, "S0": 9990, "E0": 5, "I0": 5, "Sq0": 0, "Eq0": 0,
    "H0": 0, "R0": 0, "days": 70, "dt": 1,
}

SPATIAL_CONFIG = {
    "grid_size": 50, "num_individuals": 2500, "sigma": 2.0, "beta": 0.04,
    "sigma_rate": 0.2, "gamma": 0.1, "v1": 1 / 5, "v2": 1 / 3,
    "isolation_duration": 14, "days": 100, "dt": 1, "initial_infected": 20,
    "transmission_distance": 4.0, "seed": 42,
}


def default_parameters():
    """Return all default model configurations as one dictionary (for JSON export)."""
    return {
        "si": dict(SI_CONFIG),
        "sir": dict(SIR_CONFIG),
        "seir": dict(SEIR_CONFIG),
        "isolation_seir": dict(ISOLATION_CONFIG),
        "spatial_brownian": dict(SPATIAL_CONFIG),
        "hubei_population": HUBEI_POPULATION,
    }


def ensure_directories():
    """Create all data, configuration, output and report directories if they are missing."""
    for directory in (DATA_DIR, CONFIG_DIR, OUTPUT_DIR, IMAGES_DIR, SPATIAL_FRAMES_DIR,
                      OUTPUT_DATA_DIR, RESULTS_DIR, REPORTS_DIR):
        os.makedirs(directory, exist_ok=True)


def save_json(data, path):
    """Write a dictionary to a JSON file, creating the parent directory if needed."""
    directory = os.path.dirname(path)
    if directory:
        os.makedirs(directory, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2, ensure_ascii=False, default=str)
    return path


def load_json(path):
    """Read a JSON file; return None (and log an error) if it cannot be read."""
    try:
        with open(path, "r", encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, ValueError) as exc:
        logger.error("could not load JSON file '%s': %s", path, exc)
        return None
