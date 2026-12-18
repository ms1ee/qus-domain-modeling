"""Project paths and JSON helpers.

All paths are resolved relative to the project root (the parent directory of
``src``), so the program can be started from any working directory.
"""

import json
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent

DATA_DIR = PROJECT_ROOT / "data"
RAW_DATA_FILE = DATA_DIR / "epidemic_data.xlsx"
RAW_BACKUP_DIR = DATA_DIR / "backup"

CONFIG_DIR = PROJECT_ROOT / "config"
MODEL_PARAMETER_FILE = CONFIG_DIR / "model_parameters_default.json"

OUTPUT_DIR = PROJECT_ROOT / "output"
IMAGES_DIR = OUTPUT_DIR / "images"
FRAMES_DIR = IMAGES_DIR / "spatial_spread_frames"
PROCESSED_DIR = OUTPUT_DIR / "data"
RESULTS_DIR = OUTPUT_DIR / "results"
REPORTS_DIR = OUTPUT_DIR / "reports"

# Data-related constants
HUBEI_POPULATION = 58_500_000
INCUBATION_WINDOW_DAYS = 5
EXPECTED_RAW_ROWS = 77
TRAIN_FRACTION = 0.8

ALL_DIRECTORIES = (
    DATA_DIR,
    RAW_BACKUP_DIR,
    CONFIG_DIR,
    OUTPUT_DIR,
    IMAGES_DIR,
    FRAMES_DIR,
    PROCESSED_DIR,
    RESULTS_DIR,
    REPORTS_DIR,
)


def ensure_directories():
    """Create every project and output directory that does not exist yet."""
    for directory in ALL_DIRECTORIES:
        directory.mkdir(parents=True, exist_ok=True)


def save_json(path, data):
    """Write ``data`` as pretty-printed JSON, creating parent directories."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2, ensure_ascii=False)


def load_json(path):
    """Load a JSON object from ``path``.

    Raises:
        ValueError: if the file is missing, is not valid JSON, or does not
            contain a JSON object.
    """
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except FileNotFoundError as exc:
        raise ValueError(f"Configuration file not found: {path}") from exc
    except json.JSONDecodeError as exc:
        raise ValueError(f"Invalid JSON in {path}: {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError(f"Configuration file {path} must contain a JSON object")
    return data
