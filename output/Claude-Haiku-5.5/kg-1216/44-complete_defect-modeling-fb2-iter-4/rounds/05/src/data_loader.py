"""Loading and structural validation of the Beijing Subway dataset.

The dataset lives in ``subway_data.json`` next to this module and has the form::

    {"stations": [{"name": str, "lines": [str]}],
     "connections": [{"source": str, "dest": str, "distance": int, "line": str}]}
"""

import json
import os

# Absolute path of the dataset file; valid regardless of the current working directory.
DATA_FILE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "subway_data.json")


class DataLoadError(Exception):
    """Raised when the subway dataset cannot be read or has an invalid structure."""


def validate_subway_data(data):
    """Check that a parsed dataset has the expected top-level structure.

    Raises:
        DataLoadError: if the structure is invalid.
    """
    if not isinstance(data, dict):
        raise DataLoadError("subway data must be a JSON object")

    stations = data.get("stations")
    connections = data.get("connections")
    if not isinstance(stations, list):
        raise DataLoadError("subway data must contain a 'stations' list")
    if not isinstance(connections, list):
        raise DataLoadError("subway data must contain a 'connections' list")

    for index, station in enumerate(stations):
        if not isinstance(station, dict) or "name" not in station:
            raise DataLoadError(f"station entry #{index} must be an object with a 'name'")
        lines = station.get("lines", [])
        if not isinstance(lines, list):
            raise DataLoadError(f"station '{station.get('name')}' has a non-list 'lines' field")

    required = ("source", "dest", "distance", "line")
    for index, connection in enumerate(connections):
        if not isinstance(connection, dict):
            raise DataLoadError(f"connection entry #{index} must be an object")
        for key in required:
            if key not in connection:
                raise DataLoadError(f"connection entry #{index} is missing field '{key}'")


def load_subway_data(path):
    """Load the subway dataset from a JSON file.

    Args:
        path: path of the JSON file.

    Returns:
        dict: the JSON content of the file.

    Raises:
        DataLoadError: if the file is missing, malformed or structurally invalid.
    """
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except FileNotFoundError as exc:
        raise DataLoadError(f"data file not found: {path}") from exc
    except json.JSONDecodeError as exc:
        raise DataLoadError(f"data file is not valid JSON: {exc}") from exc
    except OSError as exc:
        raise DataLoadError(f"cannot read data file: {exc}") from exc

    validate_subway_data(data)
    return data
