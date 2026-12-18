"""Project paths, default model parameters and JSON configuration helpers."""

import json
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent

DATA_DIR = PROJECT_ROOT / "data"
RAW_DATA_PATH = DATA_DIR / "epidemic_data.xlsx"
CONFIG_DIR = PROJECT_ROOT / "config"
CONFIG_JSON_PATH = CONFIG_DIR / "model_parameters.json"

OUTPUT_DIR = PROJECT_ROOT / "output"
IMAGE_DIR = OUTPUT_DIR / "images"
SPATIAL_FRAME_DIR = IMAGE_DIR / "spatial_spread_frames"
DATA_OUT_DIR = OUTPUT_DIR / "data"
RESULT_DIR = OUTPUT_DIR / "results"
REPORT_DIR = OUTPUT_DIR / "reports"

# Hubei Province population used to convert the case data into compartments.
HUBEI_POPULATION = 58_500_000
# Mean incubation period (days) used to estimate the exposed compartment from data.
DATA_INCUBATION_DAYS = 10

# Model parameters written to the JSON configuration file.
MODEL_PARAMETERS = {
    "SI": {
        "N": 10000, "beta": 0.01, "r": 10, "S0": 9999, "I0": 1,
        "days": 200, "dt": 1.0,
    },
    "SIR": {
        "N": 10000, "beta": 0.05, "gamma": 0.1, "S0": None, "I0": 1,
        "R0": 0, "days": 100, "dt": 1.0,
    },
    "SEIR": {
        "N": 10000, "beta": 0.03, "sigma": 0.1, "gamma": 0.1, "S0": None,
        "E0": 0, "I0": 1, "R0": 0, "days": 160, "dt": 1.0,
        "latent_infectiousness": 0.0,
    },
    "ISOLATION_SEIR": {
        "N": 58500000, "beta": 0.4, "sigma": 0.2, "gamma": 0.1, "q": 1e-6,
        "deltaI": 0.13, "gammaI": 0.007, "lambda_val": 0.05, "deltaH": 0.02,
        "alpha": 0.05, "S0": None, "E0": 0, "I0": 100, "Sq0": 0, "Eq0": 0,
        "H0": 0, "R0": 0, "days": 70, "dt": 1.0,
    },
    "SPATIAL": {
        "grid_size": 50, "num_individuals": 2500, "sigma": 2.0, "beta": 0.04,
        "sigma_rate": 0.1, "gamma": 0.1, "v1": 1 / 5, "v2": 1 / 3,
        "isolation_duration": 14, "days": 200, "dt": 1.0,
        "initial_infected": 10, "latent_infectiousness": 0.5, "seed": 42,
        "snapshot_interval": 5,
    },
    "DATA": {
        "population": HUBEI_POPULATION,
        "incubation_days": DATA_INCUBATION_DAYS,
    },
    "ESTIMATION": {
        "method": "least_squares", "max_iterations": 500, "tolerance": 1e-10,
    },
}


def ensure_output_dirs():
    """Create every output and configuration directory if it does not exist."""
    for directory in (CONFIG_DIR, DATA_DIR, IMAGE_DIR, SPATIAL_FRAME_DIR,
                      DATA_OUT_DIR, RESULT_DIR, REPORT_DIR):
        directory.mkdir(parents=True, exist_ok=True)


def save_config_json(path=CONFIG_JSON_PATH):
    """Write the model parameter configuration as JSON and return its path."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        json.dump(MODEL_PARAMETERS, handle, indent=2)
    return path


def load_config_json(path=CONFIG_JSON_PATH):
    """Load a JSON configuration file; raises ValueError if the content is not an object."""
    with Path(path).open("r", encoding="utf-8") as handle:
        data = json.load(handle)
    if not isinstance(data, dict):
        raise ValueError(f"configuration file {path} must contain a JSON object")
    return data
