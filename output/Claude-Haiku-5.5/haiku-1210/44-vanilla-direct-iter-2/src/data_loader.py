"""Loading and saving of the Beijing Subway dataset (``subway_data.json``)."""

from __future__ import annotations

import json
import os

# Absolute path of src/subway_data.json, valid regardless of the working directory.
DATA_FILE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "subway_data.json")


def _validate_structure(data):
    """Check that the loaded JSON has the expected top-level structure."""
    if not isinstance(data, dict):
        raise ValueError("subway data must be a JSON object")
    if not isinstance(data.get("stations"), list):
        raise ValueError("subway data must contain a 'stations' list")
    if not isinstance(data.get("connections"), list):
        raise ValueError("subway data must contain a 'connections' list")


def load_subway_data(path=DATA_FILE_PATH) -> dict:
    """Load and return the JSON content of the subway dataset.

    Raises:
        OSError: if the file cannot be read.
        ValueError: if the JSON is malformed or has an unexpected structure.
    """
    with open(path, "r", encoding="utf-8") as handle:
        data = json.load(handle)
    _validate_structure(data)
    return data


def save_subway_data(data, path=DATA_FILE_PATH):
    """Persist subway data to a JSON file (UTF-8, pretty-printed)."""
    _validate_structure(data)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, ensure_ascii=False, indent=2)
        handle.write("\n")
