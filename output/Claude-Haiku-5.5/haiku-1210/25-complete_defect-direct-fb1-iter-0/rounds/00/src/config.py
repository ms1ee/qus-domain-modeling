"""Project paths, output directory management and JSON configuration helpers."""

import json
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"
RAW_DATA_FILE = DATA_DIR / "epidemic_data.xlsx"
OUTPUT_DIR = PROJECT_ROOT / "output"
IMAGES_DIR = OUTPUT_DIR / "images"
SPATIAL_FRAMES_DIR = IMAGES_DIR / "spatial_spread_frames"
PROCESSED_DATA_DIR = OUTPUT_DIR / "data"
RESULTS_DIR = OUTPUT_DIR / "results"
REPORTS_DIR = OUTPUT_DIR / "reports"

OUTPUT_DIRECTORIES = (
    IMAGES_DIR,
    SPATIAL_FRAMES_DIR,
    PROCESSED_DATA_DIR,
    RESULTS_DIR,
    REPORTS_DIR,
)


def ensure_output_dirs():
    """Create every output directory used by the program if it is missing."""
    for directory in OUTPUT_DIRECTORIES:
        directory.mkdir(parents=True, exist_ok=True)


def _json_default(obj):
    """Convert numpy scalars and arrays into JSON-serialisable objects."""
    if hasattr(obj, "tolist"):
        return obj.tolist()
    if hasattr(obj, "item"):
        return obj.item()
    raise TypeError(f"Object of type {type(obj).__name__} is not JSON serialisable")


def save_json(path, data):
    """Write a dictionary to a JSON file (configuration backup)."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2, default=_json_default)
    except OSError as exc:
        raise OSError(f"Could not write JSON file {path}: {exc}") from exc
    return path


def load_json(path):
    """Read a JSON configuration file and return its content as a dictionary."""
    path = Path(path)
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except OSError as exc:
        raise OSError(f"Could not read JSON file {path}: {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError(f"Configuration file {path} must contain a JSON object")
    return data
