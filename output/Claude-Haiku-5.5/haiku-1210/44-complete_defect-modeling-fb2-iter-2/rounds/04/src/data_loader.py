"""Loading and saving of the Beijing Subway network dataset (subway_data.json)."""

import json
import os

# Absolute path of the dataset, valid regardless of the current working directory.
DATA_FILE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "subway_data.json")


class DataError(Exception):
    """Raised when the subway dataset is missing or structurally invalid."""


def load_subway_data(path=DATA_FILE_PATH):
    """Load the subway dataset and return its JSON content as a dict.

    The returned dict always contains the "stations" and "connections" lists.
    """
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except FileNotFoundError as exc:
        raise DataError(f"Subway data file not found: {path}") from exc
    except json.JSONDecodeError as exc:
        raise DataError(f"Subway data file is not valid JSON: {exc}") from exc
    except OSError as exc:
        raise DataError(f"Cannot read subway data file: {exc}") from exc

    if not isinstance(data, dict):
        raise DataError("Subway data root must be a JSON object")
    for key in ("stations", "connections"):
        if key not in data:
            data[key] = []
        elif not isinstance(data[key], list):
            raise DataError(f"Subway data field '{key}' must be a list")
    return data


def save_subway_data(data, path=DATA_FILE_PATH):
    """Write the dataset dict back to a JSON file."""
    try:
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(data, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
    except OSError as exc:
        raise DataError(f"Cannot write subway data file: {exc}") from exc
