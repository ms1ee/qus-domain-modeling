"""Project paths, default model parameters (from the PRD) and JSON helpers."""

import json
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"
CONFIG_DIR = PROJECT_ROOT / "config"
OUTPUT_DIR = PROJECT_ROOT / "output"
IMAGE_DIR = OUTPUT_DIR / "images"
SPATIAL_FRAME_DIR = IMAGE_DIR / "spatial_spread_frames"
PROCESSED_DATA_DIR = OUTPUT_DIR / "data"
RESULT_DIR = OUTPUT_DIR / "results"
REPORT_DIR = OUTPUT_DIR / "reports"
RAW_DATA_FILE = DATA_DIR / "epidemic_data.xlsx"
MODEL_CONFIG_FILE = CONFIG_DIR / "model_parameters.json"

# Total population of Hubei Province used for the real-data analysis.
HUBEI_POPULATION = 58500000
# Length of the incubation horizon used to estimate exposed individuals.
LATENT_DAYS = 5

DEFAULT_SI_CONFIG = {
    "N": 10000,
    "beta": 0.01,
    "r": 10,
    "S0": 9999,
    "I0": 1,
    "days": 200,
    "dt": 1.0,
}

DEFAULT_SIR_CONFIG = {
    "N": 10000,
    "beta": 0.05,
    "gamma": 0.1,
    "S0": 9999,
    "I0": 1,
    "R0": 0,  # initial number of recovered individuals
    "days": 100,
    "dt": 1.0,
}

DEFAULT_SEIR_CONFIG = {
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
    "latent_infectiousness": 0.0,
}

DEFAULT_ISOLATION_CONFIG = {
    "N": 10000,
    "beta": 0.3,
    "sigma": 0.2,
    "gamma": 0.1,
    "q": 0.000001,
    "deltaI": 0.13,
    "gammaI": 0.007,
    "lambda_val": 0.05,
    "deltaH": 0.05,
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
}

DEFAULT_SPATIAL_CONFIG = {
    "grid_size": 50,
    "num_individuals": 2500,
    "sigma": 2.0,
    "beta": 0.04,
    "sigma_rate": 0.1,
    "gamma": 0.1,
    "v1": 1.0 / 5.0,
    "v2": 1.0 / 3.0,
    "isolation_duration": 14,
    "days": 120,
    "dt": 1.0,
    "initial_infected": 10,
    "interaction_range": 2.0,
    "frame_interval": 10,
    "seed": 42,
}

ALL_DEFAULT_CONFIGS = {
    "SI": DEFAULT_SI_CONFIG,
    "SIR": DEFAULT_SIR_CONFIG,
    "SEIR": DEFAULT_SEIR_CONFIG,
    "ISOLATION_SEIR": DEFAULT_ISOLATION_CONFIG,
    "SPATIAL_BROWNIAN": DEFAULT_SPATIAL_CONFIG,
    "hubei_population": HUBEI_POPULATION,
    "latent_days": LATENT_DAYS,
}


def ensure_output_dirs():
    """Create every directory the program writes to."""
    for directory in (CONFIG_DIR, DATA_DIR, IMAGE_DIR, SPATIAL_FRAME_DIR,
                      PROCESSED_DATA_DIR, RESULT_DIR, REPORT_DIR):
        directory.mkdir(parents=True, exist_ok=True)


def save_json(data, path):
    """Write a dictionary to a JSON file, creating parent folders if needed."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        with path.open("w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2, ensure_ascii=False)
    except (OSError, TypeError) as exc:
        raise ValueError(f"cannot save JSON to {path}: {exc}") from exc
    return path


def load_json(path):
    """Read a JSON file and return its content as a dictionary."""
    try:
        with Path(path).open("r", encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"cannot load JSON from {path}: {exc}") from exc
