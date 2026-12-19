"""Loading and saving of the Beijing Subway dataset stored in JSON.

The dataset has the following structure:
    {"stations": [{"name": str, "lines": [str]}],
     "connections": [{"source": str, "dest": str, "distance": int, "line": str}]}
"""
import json
import os

# Absolute path of src/subway_data.json, valid regardless of the working directory.
DATA_FILE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "subway_data.json")


class DataLoadError(Exception):
    """Raised when the subway dataset cannot be read or is malformed."""


def _validate(data):
    """Check the structure of the dataset, raising DataLoadError on problems."""
    if not isinstance(data, dict):
        raise DataLoadError("Top-level JSON value must be an object")
    for key in ("stations", "connections"):
        if not isinstance(data.get(key), list):
            raise DataLoadError(f"Missing or invalid '{key}' list")

    for index, station in enumerate(data["stations"]):
        if not isinstance(station, dict) or not isinstance(station.get("name"), str):
            raise DataLoadError(f"stations[{index}] must have a string 'name'")
        lines = station.get("lines", [])
        if not isinstance(lines, list) or not all(isinstance(x, str) for x in lines):
            raise DataLoadError(f"stations[{index}].lines must be a list of strings")

    for index, conn in enumerate(data["connections"]):
        if not isinstance(conn, dict):
            raise DataLoadError(f"connections[{index}] must be an object")
        for key in ("source", "dest", "line"):
            if not isinstance(conn.get(key), str):
                raise DataLoadError(f"connections[{index}].{key} must be a string")
        distance = conn.get("distance")
        if isinstance(distance, bool) or not isinstance(distance, (int, float)):
            raise DataLoadError(f"connections[{index}].distance must be a number")


def load_subway_data(path=DATA_FILE_PATH):
    """Load and validate the subway dataset.

    Args:
        path: Path of the JSON file. Defaults to DATA_FILE_PATH.

    Returns:
        dict: The JSON content of the file.

    Raises:
        DataLoadError: If the file is missing, not valid JSON, or malformed.
    """
    if path is None:
        path = DATA_FILE_PATH
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except FileNotFoundError as exc:
        raise DataLoadError(f"Subway data file not found: {path}") from exc
    except json.JSONDecodeError as exc:
        raise DataLoadError(f"Subway data file is not valid JSON: {exc}") from exc
    except OSError as exc:
        raise DataLoadError(f"Cannot read subway data file: {exc}") from exc

    _validate(data)
    return data


def save_subway_data(data, path=DATA_FILE_PATH):
    """Validate and write the dataset back to a JSON file.

    Args:
        data: Dataset dictionary in the documented structure.
        path: Destination file path.

    Raises:
        DataLoadError: If the data is malformed or cannot be written.
    """
    _validate(data)
    try:
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(data, handle, ensure_ascii=False, indent=2)
    except OSError as exc:
        raise DataLoadError(f"Cannot write subway data file: {exc}") from exc
