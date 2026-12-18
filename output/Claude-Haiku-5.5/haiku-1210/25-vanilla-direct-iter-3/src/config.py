"""Project-wide configuration: file-system paths, constants and JSON helpers.

Model default parameters live next to each model (``DEFAULT_CONFIG``); this
module only holds paths, global constants and JSON utilities so that the
models do not depend on the I/O layer.
"""

import json
from pathlib import Path

import numpy as np

PROJECT_ROOT = Path(__file__).resolve().parent.parent

DATA_DIR = PROJECT_ROOT / "data"
RAW_DATA_FILE = DATA_DIR / "epidemic_data.xlsx"

OUTPUT_DIR = PROJECT_ROOT / "output"
IMAGES_DIR = OUTPUT_DIR / "images"
SPATIAL_FRAMES_DIR = IMAGES_DIR / "spatial_spread_frames"
PROCESSED_DATA_DIR = OUTPUT_DIR / "data"
RESULTS_DIR = OUTPUT_DIR / "results"
REPORTS_DIR = OUTPUT_DIR / "reports"

CONFIG_DIR = PROJECT_ROOT / "config"
MODEL_CONFIG_FILE = CONFIG_DIR / "model_parameters.json"

# Hubei Province population used for the real-data modelling (approximate).
HUBEI_POPULATION = 58_500_000

# Number of days an exposed case is assumed to remain latent (used when
# reconstructing the exposed compartment from cumulative confirmed cases).
LATENT_DAYS = 5


def ensure_directories():
    """Create every output and data directory used by the program."""
    for directory in (
        DATA_DIR,
        IMAGES_DIR,
        SPATIAL_FRAMES_DIR,
        PROCESSED_DATA_DIR,
        RESULTS_DIR,
        REPORTS_DIR,
        CONFIG_DIR,
    ):
        directory.mkdir(parents=True, exist_ok=True)


def _json_default(obj):
    """Serialise numpy scalars/arrays and paths for JSON output."""
    if isinstance(obj, np.generic):
        return obj.item()
    if isinstance(obj, np.ndarray):
        return obj.tolist()
    if isinstance(obj, Path):
        return str(obj)
    raise TypeError(f"Object of type {type(obj).__name__} is not JSON serialisable")


def save_json(data, path):
    """Write ``data`` as pretty-printed UTF-8 JSON, creating parent folders."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2, ensure_ascii=False, default=_json_default)
    return str(path)


def load_json(path):
    """Read a JSON file; raises ``FileNotFoundError``/``ValueError`` on failure."""
    with open(path, "r", encoding="utf-8") as handle:
        return json.load(handle)
