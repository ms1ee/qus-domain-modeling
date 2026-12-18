"""Project paths, output locations and JSON configuration helpers."""

import json
import logging
from pathlib import Path

logger = logging.getLogger(__name__)

PROJECT_ROOT = Path(__file__).resolve().parent.parent

DATA_DIR = PROJECT_ROOT / "data"
RAW_DATA_FILE = DATA_DIR / "epidemic_data.xlsx"

CONFIG_DIR = PROJECT_ROOT / "config"
CONFIG_FILE = CONFIG_DIR / "model_parameters.json"

OUTPUT_DIR = PROJECT_ROOT / "output"
IMAGES_DIR = OUTPUT_DIR / "images"
SPATIAL_FRAMES_DIR = IMAGES_DIR / "spatial_spread_frames"
DATA_OUTPUT_DIR = OUTPUT_DIR / "data"
RESULTS_DIR = OUTPUT_DIR / "results"
REPORTS_DIR = OUTPUT_DIR / "reports"

# Population of Hubei Province used to convert case counts into compartments.
HUBEI_POPULATION = 58500000
# Average length (days) of the window used to estimate currently exposed people.
LATENT_DAYS = 5


def ensure_output_dirs():
    """Create every output and configuration directory if it does not exist."""
    for directory in (CONFIG_DIR, IMAGES_DIR, SPATIAL_FRAMES_DIR, DATA_OUTPUT_DIR,
                      RESULTS_DIR, REPORTS_DIR):
        directory.mkdir(parents=True, exist_ok=True)


def save_json(data, path):
    """Write a dictionary to a JSON file (UTF-8)."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2, ensure_ascii=False)


def load_json(path):
    """Read a JSON file and return its content as a dictionary.

    Raises ValueError if the file cannot be read or does not contain a JSON object.
    """
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"cannot read configuration file {path}: {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError(f"configuration file {path} must contain a JSON object")
    return data


def load_or_create_configuration(defaults):
    """Return the model parameters, creating the JSON configuration file if missing.

    Values found in the JSON file override the defaults section by section.
    """
    if CONFIG_FILE.exists():
        try:
            loaded = load_json(CONFIG_FILE)
        except ValueError as exc:
            logger.warning("Using default parameters: %s", exc)
            loaded = {}
        return {key: {**value, **loaded.get(key, {})} for key, value in defaults.items()}
    save_json(defaults, CONFIG_FILE)
    return {key: dict(value) for key, value in defaults.items()}
