"""
Data loading utilities for the Beijing Subway network.

The network dataset lives in ``subway_data.json`` next to this module.
``DATA_FILE_PATH`` is resolved relative to this file, so the path is valid
regardless of the current working directory.
"""

import json
import os

DATA_FILE_PATH = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "subway_data.json"
)


class DataLoadError(Exception):
    """Raised when the subway dataset cannot be read or parsed."""


def load_subway_data(path):
    """
    Load the subway dataset from a JSON file.

    Args:
        path: Path of the JSON file to read.

    Returns:
        dict: The JSON content, with the shape
              {"stations": [{"name": str, "lines": [str]}],
               "connections": [{"source": str, "dest": str,
                                "distance": int, "line": str}]}

    Raises:
        DataLoadError: If the file is missing, malformed or not a JSON object.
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
    return data


def save_subway_data(data, path=DATA_FILE_PATH):
    """
    Write a subway dataset back to a JSON file.

    Args:
        data: Dataset dictionary in the same shape returned by load_subway_data.
        path: Destination file path.

    Raises:
        DataLoadError: If the file cannot be written.
    """
    try:
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(data, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
    except OSError as exc:
        raise DataLoadError(f"Cannot write subway data file: {exc}") from exc
