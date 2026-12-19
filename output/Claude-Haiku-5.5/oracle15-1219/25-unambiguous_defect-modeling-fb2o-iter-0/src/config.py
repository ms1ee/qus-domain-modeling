"""Project paths, runtime settings and JSON configuration helpers."""

from __future__ import annotations

import json
import logging
import os

from models.isolation_seir_model import DEFAULT_CONFIG as ISOLATION_DEFAULTS
from models.seir_model import DEFAULT_CONFIG as SEIR_DEFAULTS
from models.sir_model import DEFAULT_CONFIG as SIR_DEFAULTS
from models.si_model import DEFAULT_CONFIG as SI_DEFAULTS
from models.spatial_brownian_model import DEFAULT_CONFIG as SPATIAL_DEFAULTS

logger = logging.getLogger(__name__)

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(SRC_DIR)

DATA_DIR = os.path.join(PROJECT_ROOT, "data")
RAW_DATA_FILE = os.path.join(DATA_DIR, "epidemic_data.xlsx")
CONFIG_DIR = os.path.join(PROJECT_ROOT, "config")
CONFIG_FILE = os.path.join(CONFIG_DIR, "model_config.json")

OUTPUT_DIR = os.path.join(PROJECT_ROOT, "output")
IMAGES_DIR = os.path.join(OUTPUT_DIR, "images")
FRAMES_DIR = os.path.join(IMAGES_DIR, "spatial_spread_frames")
PROCESSED_DIR = os.path.join(OUTPUT_DIR, "data")
RESULTS_DIR = os.path.join(OUTPUT_DIR, "results")
REPORTS_DIR = os.path.join(OUTPUT_DIR, "reports")
RUN_LOG_FILE = os.path.join(REPORTS_DIR, "run_log.txt")

REAL_DATA_SETTINGS = {
    "population": 58500000,
    "latent_days": 5,
    "contact_rate": 20.0,
}


def build_default_config() -> dict:
    """Return the full default configuration as nested dicts."""
    return {
        "SI": dict(SI_DEFAULTS),
        "SIR": dict(SIR_DEFAULTS),
        "SEIR": dict(SEIR_DEFAULTS),
        "ISOLATION_SEIR": dict(ISOLATION_DEFAULTS),
        "SPATIAL": dict(SPATIAL_DEFAULTS),
        "REAL_DATA": dict(REAL_DATA_SETTINGS),
        "SPATIAL_OUTPUT": {"frame_interval": 5, "seeds": [1, 2, 3]},
        "SENSITIVITY": {"variations": [-0.2, -0.1, 0.1, 0.2]},
    }


def ensure_directories() -> None:
    """Create all input/output directories used by the program."""
    for folder in (DATA_DIR, CONFIG_DIR, IMAGES_DIR, FRAMES_DIR,
                   PROCESSED_DIR, RESULTS_DIR, REPORTS_DIR):
        os.makedirs(folder, exist_ok=True)


def save_config(config: dict, path: str = CONFIG_FILE) -> str:
    """Write the configuration as JSON."""
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(config, handle, indent=2, ensure_ascii=False)
    logger.info("saved configuration to %s", path)
    return path


def load_config(path: str = CONFIG_FILE) -> dict:
    """Load configuration from JSON, falling back to defaults on any error.

    Section values loaded from the file override the defaults key by key.
    """
    defaults = build_default_config()
    if not os.path.isfile(path):
        logger.info("no configuration file at %s; using defaults", path)
        return defaults
    try:
        with open(path, "r", encoding="utf-8") as handle:
            loaded = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        logger.error("cannot read configuration %s: %s", path, exc)
        return defaults
    if not isinstance(loaded, dict):
        logger.error("configuration root must be an object; using defaults")
        return defaults
    for section, values in loaded.items():
        if isinstance(values, dict) and isinstance(defaults.get(section),
                                                   dict):
            defaults[section].update(values)
        else:
            defaults[section] = values
    return defaults
