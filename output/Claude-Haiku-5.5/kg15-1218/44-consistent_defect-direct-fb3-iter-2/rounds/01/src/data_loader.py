"""Loading and validation of the Beijing Subway dataset (subway_data.json)."""

import json
import os

# Absolute path of the dataset file, valid regardless of the current working directory.
DATA_FILE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "subway_data.json")


class DataLoadError(Exception):
    """Raised when the subway dataset cannot be read or has an invalid structure."""


def _is_number(value):
    """Return True for int/float values that are not booleans."""
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def validate_subway_data(data):
    """Check that the loaded JSON content has the expected structure.

    Expected structure:
        {"stations": [{"name": str, "lines": [str]}],
         "connections": [{"source": str, "dest": str, "distance": int, "line": str}]}

    Raises:
        DataLoadError: if the structure is invalid.
    """
    if not isinstance(data, dict):
        raise DataLoadError("Top-level JSON value must be an object")

    stations = data.get("stations")
    connections = data.get("connections")
    if not isinstance(stations, list) or not isinstance(connections, list):
        raise DataLoadError("'stations' and 'connections' must both be lists")

    for index, station in enumerate(stations):
        if not isinstance(station, dict):
            raise DataLoadError(f"Station entry #{index} must be an object")
        name = station.get("name")
        if not isinstance(name, str) or not name.strip():
            raise DataLoadError(f"Station entry #{index} has an invalid 'name'")
        lines = station.get("lines", [])
        if not isinstance(lines, list) or not all(isinstance(x, str) for x in lines):
            raise DataLoadError(f"Station '{name}' has an invalid 'lines' list")

    for index, conn in enumerate(connections):
        if not isinstance(conn, dict):
            raise DataLoadError(f"Connection entry #{index} must be an object")
        for key in ("source", "dest", "line"):
            if not isinstance(conn.get(key), str) or not conn.get(key).strip():
                raise DataLoadError(f"Connection entry #{index} has an invalid '{key}'")
        if not _is_number(conn.get("distance")):
            raise DataLoadError(f"Connection entry #{index} has an invalid 'distance'")


def load_subway_data(path):
    """Load the subway dataset from a JSON file.

    Args:
        path: path of the JSON file.

    Returns:
        dict: the JSON content of the file.

    Raises:
        DataLoadError: if the file is missing, unreadable, not valid JSON,
            or has an invalid structure.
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

    validate_subway_data(data)
    return data
