"""Project paths, default model parameters, and JSON/text persistence helpers."""

import json
import os

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(ROOT_DIR, "data")
INPUT_EXCEL_PATH = os.path.join(DATA_DIR, "epidemic_data.xlsx")

OUTPUT_DIR = os.path.join(ROOT_DIR, "output")
IMAGES_DIR = os.path.join(OUTPUT_DIR, "images")
FRAMES_DIR = os.path.join(IMAGES_DIR, "spatial_spread_frames")
PROCESSED_DIR = os.path.join(OUTPUT_DIR, "data")
RESULTS_DIR = os.path.join(OUTPUT_DIR, "results")
REPORTS_DIR = os.path.join(OUTPUT_DIR, "reports")
CONFIG_DIR = os.path.join(OUTPUT_DIR, "config")

LATENT_WINDOW_DAYS = 5
SPATIAL_FRAME_INTERVAL = 5
SPATIAL_SEEDS = (1, 2)

DATA_CONFIG = {
    "population": 58500000,          # Hubei Province population used for real-data fitting
    "latent_window_days": LATENT_WINDOW_DAYS,
}

SI_CONFIG = {
    "N": 10000, "beta": 0.01, "r": 10, "S0": 9999, "I0": 1,
    "days": 200, "dt": 0.1,
}

SIR_CONFIG = {
    "N": 10000, "beta": 0.05, "gamma": 0.1, "S0": 9999, "I0": 1, "R0": 0,
    "days": 100, "dt": 0.1,
}

SEIR_CONFIG = {
    "N": 10000, "beta": 0.03, "sigma": 0.1, "gamma": 0.1, "r": 20,
    "S0": 9999, "E0": 0, "I0": 1, "R0": 0, "days": 160, "dt": 0.1,
}

ISOLATION_CONFIG = {
    "N": 10000, "beta": 0.4, "sigma": 0.2, "gamma": 0.1, "q": 1e-6,
    "deltaI": 0.13, "gammaI": 0.007, "lambda_val": 0.05, "deltaH": 0.05,
    "alpha": 0.1, "S0": 9999, "E0": 0, "I0": 1, "Sq0": 0, "Eq0": 0,
    "H0": 0, "R0": 0, "days": 70, "dt": 0.1,
}

# Settings that switch isolation off, used for the "before isolation" baseline.
ISOLATION_BASELINE_OVERRIDES = {"q": 0.0, "alpha": 0.0}

SPATIAL_CONFIG = {
    "grid_size": 50, "num_individuals": 2500, "sigma": 2.0, "beta": 0.04,
    "sigma_rate": 0.2, "gamma": 0.1, "v1": 1.0 / 5.0, "v2": 1.0 / 3.0,
    "isolation_duration": 14, "days": 100, "dt": 1.0, "initial_infected": 10,
    "transmission_threshold": 4.0, "seed": 42,
}


def ensure_output_dirs():
    """Create every output directory used by the program."""
    for path in (OUTPUT_DIR, IMAGES_DIR, FRAMES_DIR, PROCESSED_DIR,
                 RESULTS_DIR, REPORTS_DIR, CONFIG_DIR):
        os.makedirs(path, exist_ok=True)


def _json_default(obj):
    """Convert numpy scalars/arrays and other objects into JSON-friendly values."""
    if hasattr(obj, "tolist"):
        return obj.tolist()
    if hasattr(obj, "item"):
        return obj.item()
    return str(obj)


def save_json(obj, path):
    """Write an object to a JSON file, creating parent folders when needed."""
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(obj, handle, indent=2, default=_json_default, ensure_ascii=False)
    return path


def load_json(path):
    """Read a JSON configuration file and return a dictionary."""
    with open(path, "r", encoding="utf-8") as handle:
        data = json.load(handle)
    if not isinstance(data, dict):
        raise ValueError(f"JSON configuration {path} must contain an object")
    return data


def save_model_configs(path=None):
    """Store all default model parameter sets as a JSON configuration file."""
    path = path or os.path.join(CONFIG_DIR, "model_config.json")
    payload = {
        "data": DATA_CONFIG,
        "SI": SI_CONFIG,
        "SIR": SIR_CONFIG,
        "SEIR": SEIR_CONFIG,
        "isolation_SEIR": ISOLATION_CONFIG,
        "isolation_baseline_overrides": ISOLATION_BASELINE_OVERRIDES,
        "spatial": SPATIAL_CONFIG,
        "spatial_frame_interval": SPATIAL_FRAME_INTERVAL,
        "spatial_seeds": list(SPATIAL_SEEDS),
    }
    return save_json(payload, path)


def save_csv(df, path):
    """Save a pandas DataFrame as CSV."""
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    df.to_csv(path, index=False, encoding="utf-8-sig")
    return path


def write_text_file(text, path):
    """Write a text report, creating parent folders when needed."""
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(text if text.endswith("\n") else text + "\n")
    return path
