"""Project configuration: default PRD parameters, directory layout and JSON helpers."""

import copy
import json
import logging
import os

from models.isolation_seir_model import DEFAULT_PARAMETERS as ISOLATION_SEIR_PARAMETERS
from models.seir_model import DEFAULT_PARAMETERS as SEIR_PARAMETERS
from models.si_model import DEFAULT_PARAMETERS as SI_PARAMETERS
from models.sir_model import DEFAULT_PARAMETERS as SIR_PARAMETERS
from models.spatial_brownian_model import DEFAULT_PARAMETERS as SPATIAL_PARAMETERS

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Directory layout (all paths are relative to the project root)
# ---------------------------------------------------------------------------
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(PROJECT_ROOT, "data")
OUTPUT_DIR = os.path.join(PROJECT_ROOT, "output")
IMAGE_DIR = os.path.join(OUTPUT_DIR, "images")
FRAME_DIR = os.path.join(IMAGE_DIR, "spatial_spread_frames")
PROCESSED_DIR = os.path.join(OUTPUT_DIR, "data")
RESULT_DIR = os.path.join(OUTPUT_DIR, "results")
REPORT_DIR = os.path.join(OUTPUT_DIR, "reports")
CONFIG_DIR = os.path.join(PROJECT_ROOT, "config")
EPIDEMIC_DATA_PATH = os.path.join(DATA_DIR, "epidemic_data.xlsx")
MODEL_CONFIG_PATH = os.path.join(CONFIG_DIR, "model_parameters.json")

DEFAULT_CONFIG = {
    "si": dict(SI_PARAMETERS),
    "sir": dict(SIR_PARAMETERS),
    "seir": dict(SEIR_PARAMETERS),
    "isolation_seir": dict(ISOLATION_SEIR_PARAMETERS),
    "spatial": dict(SPATIAL_PARAMETERS),
    "real_data": {"population": 58500000, "incubation_days": 5},
    "estimation": {"method": "trf", "convergence_tolerance": 1e-8},
}


def get_default_config():
    """Return a deep copy of the default configuration."""
    return copy.deepcopy(DEFAULT_CONFIG)


def load_config(path=MODEL_CONFIG_PATH):
    """Load a JSON configuration file merged onto the defaults.

    Missing or unreadable files fall back to the defaults.
    """
    config = get_default_config()
    if not os.path.isfile(path):
        return config
    try:
        with open(path, encoding="utf-8") as fh:
            stored = json.load(fh)
    except (OSError, json.JSONDecodeError) as exc:
        logger.error("Cannot read configuration %s (%s); using defaults", path, exc)
        return config
    for section, values in stored.items():
        if isinstance(values, dict) and isinstance(config.get(section), dict):
            config[section].update(values)
        else:
            config[section] = values
    return config


def save_config(config, path=MODEL_CONFIG_PATH):
    """Write the configuration dictionary to a JSON file and return the path."""
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(config, fh, indent=2, ensure_ascii=False)
    return path


def ensure_output_dirs():
    """Create every data, image, result, report and configuration directory."""
    for directory in (DATA_DIR, IMAGE_DIR, FRAME_DIR, PROCESSED_DIR,
                      RESULT_DIR, REPORT_DIR, CONFIG_DIR):
        os.makedirs(directory, exist_ok=True)
