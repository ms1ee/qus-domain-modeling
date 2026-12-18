"""Loading and saving of the Beijing Subway network dataset (subway_data.json)."""

import json
import os

# Absolute path of the dataset file, valid regardless of the current working directory.
DATA_FILE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "subway_data.json")


class DataLoadError(Exception):
    """Raised when the subway dataset cannot be read or has an invalid structure."""


def load_subway_data(path=DATA_FILE_PATH):
    """Load and validate the subway dataset.

    Args:
        path: Path to the JSON file.

    Returns:
        dict: The JSON content with keys "stations" and "connections".

    Raises:
        DataLoadError: If the file is missing, unreadable or malformed.
    """
    try:
        with open(path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
    except FileNotFoundError as exc:
        raise DataLoadError(f"Data file not found: {path}") from exc
    except (OSError, json.JSONDecodeError) as exc:
        raise DataLoadError(f"Cannot read data file {path}: {exc}") from exc
    _validate(data)
    return data


def save_subway_data(data, path=DATA_FILE_PATH):
    """Write the dataset dictionary to a JSON file.

    Args:
        data: dict with "stations" and "connections" lists.
        path: Destination file path.

    Raises:
        DataLoadError: If the file cannot be written.
    """
    try:
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(data, fh, ensure_ascii=False, indent=2)
            fh.write("\n")
    except OSError as exc:
        raise DataLoadError(f"Cannot write data file {path}: {exc}") from exc


def _validate(data):
    """Check the minimal structure of the dataset."""
    if not isinstance(data, dict):
        raise DataLoadError("Top-level JSON value must be an object")
    for key in ("stations", "connections"):
        if not isinstance(data.get(key), list):
            raise DataLoadError(f"Missing or invalid '{key}' list in data file")
    for station in data["stations"]:
        if not isinstance(station, dict) or not isinstance(station.get("name"), str):
            raise DataLoadError("Every station entry must be an object with a string 'name'")
        if not isinstance(station.get("lines", []), list):
            raise DataLoadError(f"Station '{station.get('name')}' has invalid 'lines'")
    for conn in data["connections"]:
        if not isinstance(conn, dict) or not all(k in conn for k in ("source", "dest", "distance", "line")):
            raise DataLoadError("Every connection needs 'source', 'dest', 'distance' and 'line'")
