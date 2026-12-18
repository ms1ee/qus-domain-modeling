"""Project-wide paths, runtime settings and small file helpers.

All output locations follow the output directory structure of the PRD
(Section 5.5). Paths are resolved relative to the project root, which is the
parent directory of ``src/``.
"""

import json
import os

import numpy as np

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(SRC_DIR)

DATA_DIR = os.path.join(PROJECT_ROOT, "data")
CONFIG_DIR = os.path.join(PROJECT_ROOT, "config")
OUTPUT_DIR = os.path.join(PROJECT_ROOT, "output")
IMAGES_DIR = os.path.join(OUTPUT_DIR, "images")
SPATIAL_FRAMES_DIR = os.path.join(IMAGES_DIR, "spatial_spread_frames")
DATA_OUTPUT_DIR = os.path.join(OUTPUT_DIR, "data")
RESULTS_DIR = os.path.join(OUTPUT_DIR, "results")
REPORTS_DIR = os.path.join(OUTPUT_DIR, "reports")

EPIDEMIC_DATA_FILE = os.path.join(DATA_DIR, "epidemic_data.xlsx")
MODEL_PARAMETERS_FILE = os.path.join(CONFIG_DIR, "model_parameters.json")

ALL_DIRECTORIES = (
    DATA_DIR,
    CONFIG_DIR,
    OUTPUT_DIR,
    IMAGES_DIR,
    SPATIAL_FRAMES_DIR,
    DATA_OUTPUT_DIR,
    RESULTS_DIR,
    REPORTS_DIR,
)


def ensure_directories():
    """Create every directory used by the program if it does not exist."""
    for directory in ALL_DIRECTORIES:
        os.makedirs(directory, exist_ok=True)


def _json_default(obj):
    """Serialize numpy scalars and arrays for JSON output."""
    if isinstance(obj, np.generic):
        return obj.item()
    if isinstance(obj, np.ndarray):
        return obj.tolist()
    raise TypeError(f"Object of type {type(obj).__name__} is not JSON serializable")


def _ensure_parent(path):
    """Create the parent directory of ``path`` if needed."""
    parent = os.path.dirname(os.path.abspath(path))
    os.makedirs(parent, exist_ok=True)


def save_json(data, path):
    """Write ``data`` as pretty-printed JSON to ``path``."""
    _ensure_parent(path)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2, ensure_ascii=False, default=_json_default)


def load_json(path, default=None):
    """Read a JSON file; return ``default`` if it is missing or malformed."""
    if not os.path.isfile(path):
        return default
    try:
        with open(path, "r", encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, json.JSONDecodeError):
        return default


def load_model_overrides(path=MODEL_PARAMETERS_FILE):
    """Load per-model parameter overrides from the JSON configuration file.

    The file maps model keys (``SI``, ``SIR``, ``SEIR``, ``ISOLATION``,
    ``SPATIAL``) to dictionaries of configuration values.
    """
    data = load_json(path, default={})
    if not isinstance(data, dict):
        return {}
    return data


def write_lines(path, lines):
    """Write a list of text lines to ``path`` using UTF-8 encoding."""
    _ensure_parent(path)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(str(line) for line in lines) + "\n")
