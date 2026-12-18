"""Data loading utilities for the Beijing Subway network dataset.

The dataset is stored in ``subway_data.json`` next to this module, so the
resolved path is valid regardless of the current working directory.
"""

import json
import os

_MODULE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_FILE_PATH = os.path.join(_MODULE_DIR, "subway_data.json")


class DataLoadError(Exception):
    """Raised when the subway dataset cannot be read or has a malformed structure."""


def _validate_structure(data, path):
    """Check the top-level structure of the dataset.

    Raises:
        DataLoadError: if the structure does not match the expected schema.
    """
    if not isinstance(data, dict):
        raise DataLoadError(f"Data file {path} must contain a JSON object")

    for key in ("stations", "connections"):
        if key not in data or not isinstance(data[key], list):
            raise DataLoadError(f"Data file {path} must contain a list under '{key}'")

    for index, station in enumerate(data["stations"]):
        if not isinstance(station, dict) or not isinstance(station.get("name"), str):
            raise DataLoadError(f"Station entry #{index} must be an object with a string 'name'")
        lines = station.get("lines", [])
        if not isinstance(lines, list):
            raise DataLoadError(f"Station '{station.get('name')}' has non-list 'lines'")

    for index, conn in enumerate(data["connections"]):
        if not isinstance(conn, dict):
            raise DataLoadError(f"Connection entry #{index} must be an object")
        for key in ("source", "dest", "line"):
            if not isinstance(conn.get(key), str):
                raise DataLoadError(f"Connection entry #{index} has invalid '{key}'")
        distance = conn.get("distance")
        if isinstance(distance, bool) or not isinstance(distance, (int, float)):
            raise DataLoadError(f"Connection entry #{index} has invalid 'distance'")


def load_subway_data(path=DATA_FILE_PATH):
    """Load the subway dataset from a JSON file.

    Args:
        path: path of the JSON file. Defaults to ``DATA_FILE_PATH``.

    Returns:
        dict: the JSON content with keys ``stations`` and ``connections``.

    Raises:
        DataLoadError: if the file is missing, unreadable, or malformed.
    """
    if path is None:
        path = DATA_FILE_PATH
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except FileNotFoundError as exc:
        raise DataLoadError(f"Data file not found: {path}") from exc
    except json.JSONDecodeError as exc:
        raise DataLoadError(f"Data file is not valid JSON ({path}): {exc}") from exc
    except OSError as exc:
        raise DataLoadError(f"Cannot read data file {path}: {exc}") from exc

    _validate_structure(data, path)
    return data


def save_subway_data(data, path=DATA_FILE_PATH):
    """Write a dataset dictionary back to a JSON file.

    Args:
        data: dataset dictionary in the same schema as ``load_subway_data``.
        path: destination file path.

    Raises:
        DataLoadError: if the file cannot be written.
    """
    if path is None:
        path = DATA_FILE_PATH
    try:
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(data, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
    except OSError as exc:
        raise DataLoadError(f"Cannot write data file {path}: {exc}") from exc
