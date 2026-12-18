"""Loading of the Beijing Subway network dataset (subway_data.json)."""

import json
import os

# Absolute path of the data file, valid regardless of the current working directory.
DATA_FILE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "subway_data.json")


class DataLoadError(Exception):
    """Raised when the subway dataset cannot be read or is malformed."""


def _validate_data(data, path):
    """Check the minimal structure of the dataset and raise DataLoadError if broken."""
    if not isinstance(data, dict):
        raise DataLoadError(f"Subway data in '{path}' must be a JSON object")
    for key in ("stations", "connections"):
        if not isinstance(data.get(key), list):
            raise DataLoadError(f"Subway data in '{path}' must contain a list named '{key}'")

    for index, station in enumerate(data["stations"]):
        if not isinstance(station, dict) or not isinstance(station.get("name"), str):
            raise DataLoadError(f"Station entry #{index} must be an object with a string 'name'")
        if not isinstance(station.get("lines", []), list):
            raise DataLoadError(f"Station '{station.get('name')}' must have a list of 'lines'")

    required = ("source", "dest", "distance", "line")
    for index, conn in enumerate(data["connections"]):
        if not isinstance(conn, dict):
            raise DataLoadError(f"Connection entry #{index} must be an object")
        missing = [key for key in required if key not in conn]
        if missing:
            raise DataLoadError(f"Connection entry #{index} is missing fields: {', '.join(missing)}")


def load_subway_data(path=DATA_FILE_PATH):
    """Load and validate the subway dataset.

    Args:
        path: path of the JSON file (defaults to src/subway_data.json).

    Returns:
        dict: the JSON content of the file.

    Raises:
        DataLoadError: if the file is missing, unreadable, or malformed.
    """
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except FileNotFoundError as exc:
        raise DataLoadError(f"Subway data file not found: {path}") from exc
    except json.JSONDecodeError as exc:
        raise DataLoadError(f"Subway data file is not valid JSON: {path} ({exc})") from exc
    except OSError as exc:
        raise DataLoadError(f"Cannot read subway data file '{path}': {exc}") from exc

    _validate_data(data, path)
    return data
