"""Project paths, default parameter sets and JSON configuration helpers."""
from __future__ import annotations

import copy
import json
import logging
from pathlib import Path

from models.isolation_seir_model import ISOLATION_DEFAULTS
from models.seir_model import SEIR_DEFAULTS
from models.si_model import SI_DEFAULTS
from models.sir_model import SIR_DEFAULTS
from models.spatial_brownian_model import SPATIAL_DEFAULTS

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Paths (relative to the project root, one level above src/)
# ---------------------------------------------------------------------------
SRC_DIR = Path(__file__).resolve().parent
BASE_DIR = SRC_DIR.parent
DATA_DIR = BASE_DIR / "data"
RAW_DATA_PATH = DATA_DIR / "epidemic_data.xlsx"
CONFIG_PATH = DATA_DIR / "model_config.json"
OUTPUT_DIR = BASE_DIR / "output"
IMAGES_DIR = OUTPUT_DIR / "images"
FRAMES_DIR = IMAGES_DIR / "spatial_spread_frames"
OUTPUT_DATA_DIR = OUTPUT_DIR / "data"
RESULTS_DIR = OUTPUT_DIR / "results"
REPORTS_DIR = OUTPUT_DIR / "reports"

# ---------------------------------------------------------------------------
# Study constants
# ---------------------------------------------------------------------------
HUBEI_POPULATION = 58_500_000
EXPECTED_DATA_ROWS = 77
EXPECTED_DATA_COLUMNS = 10

DEFAULT_CONFIG = {
    "random_seed": 2024,
    "population": HUBEI_POPULATION,
    "incubation_days": 5,
    "si": dict(SI_DEFAULTS),
    "sir": dict(SIR_DEFAULTS),
    "seir": dict(SEIR_DEFAULTS),
    "isolation": dict(ISOLATION_DEFAULTS),
    "spatial": dict(SPATIAL_DEFAULTS),
    "sensitivity_variation": 0.2,
    "latent_epsilon": 0.5,
    "frame_interval": 5,
}


def ensure_output_directories() -> None:
    """Create the data, output and result directories when they are missing."""
    for directory in (DATA_DIR, OUTPUT_DATA_DIR, IMAGES_DIR, FRAMES_DIR,
                      RESULTS_DIR, REPORTS_DIR):
        directory.mkdir(parents=True, exist_ok=True)


def load_json_config(path=None) -> dict:
    """Load a JSON configuration, merging it over the defaults.

    Missing or malformed files fall back to ``DEFAULT_CONFIG`` and log an error.
    """
    config_path = Path(path) if path else CONFIG_PATH
    config = copy.deepcopy(DEFAULT_CONFIG)
    if not config_path.exists():
        logger.info("no configuration file at %s; using defaults", config_path)
        return config
    try:
        with open(config_path, encoding="utf-8") as handle:
            loaded = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        logger.error("cannot read configuration %s: %s", config_path, exc)
        return config
    if not isinstance(loaded, dict):
        logger.error("configuration %s must contain a JSON object", config_path)
        return config
    for key, value in loaded.items():
        if isinstance(value, dict) and isinstance(config.get(key), dict):
            config[key].update(value)
        else:
            config[key] = value
    return config


def save_json_config(config: dict, path=None) -> bool:
    """Write the configuration as JSON; returns False if writing fails."""
    config_path = Path(path) if path else CONFIG_PATH
    try:
        config_path.parent.mkdir(parents=True, exist_ok=True)
        with open(config_path, "w", encoding="utf-8") as handle:
            json.dump(config, handle, indent=2)
    except (OSError, TypeError) as exc:
        logger.error("cannot write configuration %s: %s", config_path, exc)
        return False
    return True
