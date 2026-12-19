"""
Data loading utilities for the Beijing Subway network.

The dataset lives in ``subway_data.json`` next to this module. The path is
resolved relative to this file, so it works from any working directory.
"""

import json
import os

_THIS_DIR = os.path.dirname(os.path.abspath(__file__))

# Absolute path of the bundled subway dataset (src/subway_data.json).
DATA_FILE_PATH = os.path.join(_THIS_DIR, "subway_data.json")


class DataLoadError(Exception):
    """Raised when the subway dataset cannot be read or is malformed."""


def _validate_structure(data, file_path):
    """Check that the loaded JSON has the expected top-level structure."""
    if not isinstance(data, dict):
        raise DataLoadError(f"Subway data in '{file_path}' must be a JSON object")

    stations = data.get("stations")
    connections = data.get("connections")
    if not isinstance(stations, list):
        raise DataLoadError("Subway data must contain a 'stations' list")
    if not isinstance(connections, list):
        raise DataLoadError("Subway data must contain a 'connections' list")

    for index, station in enumerate(stations):
        if not isinstance(station, dict) or "name" not in station:
            raise DataLoadError(f"Station entry #{index} must be an object with a 'name'")
        if "lines" in station and not isinstance(station["lines"], list):
            raise DataLoadError(f"Station '{station.get('name')}' has invalid 'lines' field")

    required_keys = ("source", "dest", "distance", "line")
    for index, conn in enumerate(connections):
        if not isinstance(conn, dict):
            raise DataLoadError(f"Connection entry #{index} must be an object")
        for key in required_keys:
            if key not in conn:
                raise DataLoadError(f"Connection entry #{index} is missing field '{key}'")


def load_subway_data(path=None):
    """
    Load the subway dataset from a JSON file.

    Args:
        path: Optional path to the JSON file. Defaults to DATA_FILE_PATH.

    Returns:
        dict: The JSON content with keys "stations" and "connections".

    Raises:
        DataLoadError: If the file is missing, unreadable, or malformed.
    """
    file_path = DATA_FILE_PATH if path is None else path
    try:
        with open(file_path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except FileNotFoundError as exc:
        raise DataLoadError(f"Subway data file not found: {file_path}") from exc
    except json.JSONDecodeError as exc:
        raise DataLoadError(f"Subway data file is not valid JSON: {exc}") from exc
    except OSError as exc:
        raise DataLoadError(f"Cannot read subway data file '{file_path}': {exc}") from exc

    _validate_structure(data, file_path)
    return data
