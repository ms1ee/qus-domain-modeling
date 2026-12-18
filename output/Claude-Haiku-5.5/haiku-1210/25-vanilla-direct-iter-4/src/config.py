"""Project paths and default parameter sets taken from the PRD.

All output locations are relative to the project root (the parent of ``src``).
"""
import json
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"
OUTPUT_DIR = PROJECT_ROOT / "output"
IMAGES_DIR = OUTPUT_DIR / "images"
FRAMES_DIR = IMAGES_DIR / "spatial_spread_frames"
PROCESSED_DIR = OUTPUT_DIR / "data"
RESULTS_DIR = OUTPUT_DIR / "results"
REPORTS_DIR = OUTPUT_DIR / "reports"
RAW_EXCEL_PATH = DATA_DIR / "epidemic_data.xlsx"

HUBEI_POPULATION = 58_500_000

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
    "latent_transmission": 0.0,
}

ISOLATION_CONFIG = {
    "N": HUBEI_POPULATION,
    "beta": 0.3,
    "sigma": 0.2,
    "gamma": 0.1,
    "q": 0.000001,
    "deltaI": 0.13,
    "gammaI": 0.007,
    "lambda_val": 0.05,
    "deltaH": 0.05,
    "alpha": 0.1,
    "S0": HUBEI_POPULATION - 200,
    "E0": 100,
    "I0": 100,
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
    "v1": 1 / 5,
    "v2": 1 / 3,
    "isolation_duration": 14,
    "days": 100,
    "dt": 1.0,
    "initial_infected": 10,
    "transmission_distance": 4.0,
    "seed": 2024,
    "snapshot_interval": 5,
}

DATA_CONFIG = {
    "N": HUBEI_POPULATION,
    "latent_days": 5.0,
    "expected_rows": 77,
}

SENSITIVITY_FACTORS = (0.5, 0.8, 1.0, 1.2, 1.5)
LATENT_WEIGHTS = (0.0, 0.5, 1.0)
ESTIMATION_DT = 0.1


def ensure_output_dirs():
    """Create every output directory used by the program."""
    for directory in (IMAGES_DIR, FRAMES_DIR, PROCESSED_DIR, RESULTS_DIR, REPORTS_DIR):
        directory.mkdir(parents=True, exist_ok=True)


def save_config_json(path=None):
    """Write all default parameter sets to a JSON configuration file."""
    target = Path(path) if path else OUTPUT_DIR / "model_parameters.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "SI": SI_CONFIG,
        "SIR": SIR_CONFIG,
        "SEIR": SEIR_CONFIG,
        "ISOLATION": ISOLATION_CONFIG,
        "SPATIAL": SPATIAL_CONFIG,
        "DATA": DATA_CONFIG,
    }
    with open(target, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2, ensure_ascii=False)
    return target


def load_config_json(path):
    """Load a JSON configuration file written by :func:`save_config_json`."""
    with open(path, "r", encoding="utf-8") as handle:
        return json.load(handle)
