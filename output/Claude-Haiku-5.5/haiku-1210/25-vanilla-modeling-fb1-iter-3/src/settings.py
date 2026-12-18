"""Project paths, default model configuration and JSON configuration handling."""

import json
import logging
from pathlib import Path

from models.isolation_seir_model import DEFAULT_CONFIG as ISOLATION_DEFAULTS
from models.seir_model import DEFAULT_CONFIG as SEIR_DEFAULTS
from models.si_model import DEFAULT_CONFIG as SI_DEFAULTS
from models.sir_model import DEFAULT_CONFIG as SIR_DEFAULTS
from models.spatial_brownian_model import DEFAULT_CONFIG as SPATIAL_DEFAULTS

LOGGER = logging.getLogger(__name__)

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"
RAW_DATA_PATH = DATA_DIR / "epidemic_data.xlsx"
OUTPUT_DIR = PROJECT_ROOT / "output"
IMAGES_DIR = OUTPUT_DIR / "images"
FRAMES_DIR = IMAGES_DIR / "spatial_spread_frames"
PROCESSED_DIR = OUTPUT_DIR / "data"
RESULTS_DIR = OUTPUT_DIR / "results"
REPORTS_DIR = OUTPUT_DIR / "reports"
CONFIG_DIR = PROJECT_ROOT / "config"
CONFIG_FILE = CONFIG_DIR / "model_parameters.json"

SENSITIVITY_FACTORS = [0.5, 0.75, 1.0, 1.25, 1.5]


def default_configs():
    """Return the default configuration of every model section."""
    return {
        "SI": dict(SI_DEFAULTS),
        "SIR": dict(SIR_DEFAULTS),
        "SEIR": dict(SEIR_DEFAULTS),
        "ISOLATION_SEIR": dict(ISOLATION_DEFAULTS),
        "SPATIAL": dict(SPATIAL_DEFAULTS),
        "SENSITIVITY": {"factors": list(SENSITIVITY_FACTORS)},
    }


def ensure_directories():
    """Create every input and output directory used by the program."""
    for directory in (DATA_DIR, CONFIG_DIR, OUTPUT_DIR, IMAGES_DIR, FRAMES_DIR,
                      PROCESSED_DIR, RESULTS_DIR, REPORTS_DIR):
        directory.mkdir(parents=True, exist_ok=True)


def save_configs(configs, path=CONFIG_FILE):
    """Write the configuration dictionary to a JSON file."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(configs, handle, indent=2, ensure_ascii=False)
    return str(path)


def load_or_create_configs(path=CONFIG_FILE):
    """Return the model configurations, overriding defaults with the JSON file.

    If the JSON file does not exist it is created from the defaults.  A corrupt
    file is reported and the defaults are used.
    """
    configs = default_configs()
    path = Path(path)
    if not path.exists():
        save_configs(configs, path)
        return configs
    try:
        with open(path, "r", encoding="utf-8") as handle:
            user = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        LOGGER.warning("cannot read configuration %s (%s); using defaults", path, exc)
        return configs
    for section, values in user.items():
        if section in configs and isinstance(values, dict):
            configs[section].update(values)
    return configs


def write_lines(path, lines):
    """Write text lines to a file, creating the parent directory if needed."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    return str(path)
