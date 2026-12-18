"""Data loading utilities for the Beijing Subway dataset.

The dataset file ``subway_data.json`` lives next to this module, so it can be
located regardless of the current working directory.
"""

import json
import os

DATA_FILE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "subway_data.json")


class DataLoadError(Exception):
    """Raised when the subway dataset cannot be read or is malformed."""


def load_subway_data(path):
    """Read the subway dataset JSON file and return its content as a dict.

    Args:
        path: Path to the JSON file.

    Returns:
        dict with the keys "stations" and "connections".

    Raises:
        DataLoadError: If the file is missing, unreadable, or malformed.
    """
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except FileNotFoundError as exc:
        raise DataLoadError(f"Subway data file not found: {path}") from exc
    except json.JSONDecodeError as exc:
        raise DataLoadError(f"Subway data file is not valid JSON: {exc}") from exc
    except OSError as exc:
        raise DataLoadError(f"Cannot read subway data file: {exc}") from exc

    if not isinstance(data, dict):
        raise DataLoadError("Subway data must be a JSON object")
    for key in ("stations", "connections"):
        if not isinstance(data.get(key), list):
            raise DataLoadError(f"Subway data is missing the '{key}' list")
    return data


def save_subway_data(path, data):
    """Write the dataset dict back to a JSON file (UTF-8, pretty printed).

    Args:
        path: Destination file path.
        data: Dataset dict with "stations" and "connections" lists.
    """
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, ensure_ascii=False, indent=2)
        handle.write("\n")
