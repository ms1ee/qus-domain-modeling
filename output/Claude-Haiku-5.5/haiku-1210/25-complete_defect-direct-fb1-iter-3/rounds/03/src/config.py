"""Project configuration: directory layout, default model parameters and JSON helpers."""

import json
import os

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(SRC_DIR)

DATA_DIR = os.path.join(PROJECT_ROOT, "data")
CONFIG_DIR = os.path.join(PROJECT_ROOT, "config")
OUTPUT_DIR = os.path.join(PROJECT_ROOT, "output")
IMAGES_DIR = os.path.join(OUTPUT_DIR, "images")
FRAMES_DIR = os.path.join(IMAGES_DIR, "spatial_spread_frames")
PROCESSED_DIR = os.path.join(OUTPUT_DIR, "data")
RESULTS_DIR = os.path.join(OUTPUT_DIR, "results")
REPORTS_DIR = os.path.join(OUTPUT_DIR, "reports")

RAW_DATA_PATH = os.path.join(DATA_DIR, "epidemic_data.xlsx")

# Hubei Province population used to convert cumulative counts into S, E, I, R.
HUBEI_POPULATION = 58500000
# Assumed incubation length (days) used to approximate exposed individuals.
INCUBATION_DAYS = 5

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
    "S0": None,  # None -> N - E0 - I0 - R0
    "E0": 0,
    "I0": 1,
    "R0": 0,
    "days": 160,
    "dt": 1.0,
    "latent_infectiousness": 0.0,
}

ISOLATION_CONFIG = {
    "N": 10000,
    "beta": 0.4,
    "sigma": 0.2,
    "gamma": 0.1,
    "q": 0.000001,
    "deltaI": 0.13,
    "gammaI": 0.007,
    "lambda_val": 0.01,
    "deltaH": 0.1,
    "alpha": 0.1,
    "S0": 9999,
    "E0": 0,
    "I0": 1,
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
    "isolation_enabled": True,
    "frame_interval": 5,
    "seed": 42,
}


def ensure_directories():
    """Create every output and data directory used by the program."""
    for path in (DATA_DIR, CONFIG_DIR, IMAGES_DIR, FRAMES_DIR,
                 PROCESSED_DIR, RESULTS_DIR, REPORTS_DIR):
        os.makedirs(path, exist_ok=True)


def default_configuration():
    """Return all default model parameter sets as one nested dictionary."""
    return {
        "SI": dict(SI_CONFIG),
        "SIR": dict(SIR_CONFIG),
        "SEIR": dict(SEIR_CONFIG),
        "isolation_SEIR": dict(ISOLATION_CONFIG),
        "spatial_brownian": dict(SPATIAL_CONFIG),
        "hubei_population": HUBEI_POPULATION,
        "incubation_days": INCUBATION_DAYS,
    }


def save_json(path, data):
    """Write ``data`` as indented JSON, creating parent directories if needed."""
    try:
        directory = os.path.dirname(path)
        if directory:
            os.makedirs(directory, exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2)
    except OSError as exc:
        raise OSError(f"could not write JSON file {path}: {exc}") from exc


def load_json(path):
    """Read and return a JSON file."""
    try:
        with open(path, encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"could not read JSON file {path}: {exc}") from exc
