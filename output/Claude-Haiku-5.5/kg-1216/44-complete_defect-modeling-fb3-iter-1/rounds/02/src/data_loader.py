"""Loads and persists the Beijing Subway dataset stored in subway_data.json."""

import json
import os

from errors import DataError

# Absolute path of src/subway_data.json, valid regardless of the working directory.
DATA_FILE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "subway_data.json")

REQUIRED_KEYS = ("stations", "connections")


def validate_subway_data(data):
    """Check the top-level structure of a subway dataset.

    Raises DataError if the structure is not usable. Returns the data unchanged.
    """
    if not isinstance(data, dict):
        raise DataError("Subway data must be a JSON object")
    for key in REQUIRED_KEYS:
        if key not in data:
            raise DataError(f"Subway data is missing the '{key}' section")
        if not isinstance(data[key], list):
            raise DataError(f"Subway data section '{key}' must be a list")
    return data


def load_subway_data(path=DATA_FILE_PATH):
    """Load the JSON content of the subway dataset file and return it as a dict."""
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except FileNotFoundError as exc:
        raise DataError(f"Subway data file not found: {path}") from exc
    except json.JSONDecodeError as exc:
        raise DataError(f"Subway data file is not valid JSON: {path} ({exc})") from exc
    except OSError as exc:
        raise DataError(f"Cannot read subway data file: {path} ({exc})") from exc
    return validate_subway_data(data)


def save_subway_data(data, path=DATA_FILE_PATH):
    """Write the dataset back to a JSON file (UTF-8, human-readable)."""
    validate_subway_data(data)
    try:
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(data, handle, ensure_ascii=False, indent=2)
    except OSError as exc:
        raise DataError(f"Cannot write subway data file: {path} ({exc})") from exc
    return path
