"""Project configuration: paths, default model parameters and JSON helpers."""

import json
from pathlib import Path

from models.isolation_seir_model import DEFAULT_ISOLATION_CONFIG
from models.seir_model import DEFAULT_SEIR_CONFIG
from models.si_model import DEFAULT_SI_CONFIG
from models.sir_model import DEFAULT_SIR_CONFIG
from models.spatial_brownian_model import DEFAULT_SPATIAL_CONFIG

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"
RAW_DATA_FILE = DATA_DIR / "epidemic_data.xlsx"
CONFIG_DIR = PROJECT_ROOT / "config"
CONFIG_FILE = CONFIG_DIR / "model_parameters.json"
OUTPUT_DIR = PROJECT_ROOT / "output"
IMAGES_DIR = OUTPUT_DIR / "images"
FRAMES_DIR = IMAGES_DIR / "spatial_spread_frames"
PROCESSED_DIR = OUTPUT_DIR / "data"
RESULTS_DIR = OUTPUT_DIR / "results"
REPORTS_DIR = OUTPUT_DIR / "reports"

POPULATION_HUBEI = 58_500_000  # approximate population of Hubei Province
LATENT_DAYS_FOR_E = 5          # latent window used to estimate exposed individuals


def ensure_directories():
    """Create every output directory used by the program."""
    for directory in (IMAGES_DIR, FRAMES_DIR, PROCESSED_DIR, RESULTS_DIR, REPORTS_DIR, CONFIG_DIR):
        directory.mkdir(parents=True, exist_ok=True)


def default_parameters():
    """Return a fresh copy of all default model parameter dictionaries."""
    return {
        "SI": dict(DEFAULT_SI_CONFIG),
        "SIR": dict(DEFAULT_SIR_CONFIG),
        "SEIR": dict(DEFAULT_SEIR_CONFIG),
        "isolation_SEIR": dict(DEFAULT_ISOLATION_CONFIG),
        "spatial_brownian": dict(DEFAULT_SPATIAL_CONFIG),
    }


def save_config(path=CONFIG_FILE):
    """Write the default parameters to a JSON configuration file."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        json.dump(default_parameters(), handle, indent=2)
    return path


def load_config(path=CONFIG_FILE):
    """Load a JSON configuration file and return its contents as a dictionary."""
    with Path(path).open("r", encoding="utf-8") as handle:
        return json.load(handle)


def resolve_parameters(path=CONFIG_FILE):
    """Return the parameters, overridden by values stored in the JSON config file if present.

    If the configuration file does not exist it is created with the defaults.
    """
    params = default_parameters()
    path = Path(path)
    if not path.exists():
        save_config(path)
        return params
    try:
        loaded = load_config(path)
    except (OSError, json.JSONDecodeError):
        return params
    for key, values in loaded.items():
        if key in params and isinstance(values, dict):
            params[key].update(values)
    return params
