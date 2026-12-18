"""Loading and validation of the Beijing Subway dataset (subway_data.json)."""

import json
import os

# Absolute path of the dataset file. It is resolved relative to this module,
# so it stays valid regardless of the current working directory.
DATA_FILE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "subway_data.json")


class DataLoadError(Exception):
    """Raised when the subway dataset cannot be read or has an invalid structure."""


def _validate_structure(data):
    """Check that the decoded JSON follows the expected dataset schema.

    Args:
        data: the decoded JSON value.

    Raises:
        DataLoadError: if the structure is invalid.
    """
    if not isinstance(data, dict):
        raise DataLoadError("Top-level JSON value must be an object")

    stations = data.get("stations")
    connections = data.get("connections")
    if not isinstance(stations, list):
        raise DataLoadError("'stations' must be a list")
    if not isinstance(connections, list):
        raise DataLoadError("'connections' must be a list")

    for index, station in enumerate(stations):
        if not isinstance(station, dict):
            raise DataLoadError(f"Station #{index} must be an object")
        name = station.get("name")
        if not isinstance(name, str) or not name.strip():
            raise DataLoadError(f"Station #{index} has an invalid 'name'")
        lines = station.get("lines", [])
        if not isinstance(lines, list) or not all(isinstance(x, str) for x in lines):
            raise DataLoadError(f"Station '{name}' has an invalid 'lines' list")

    for index, conn in enumerate(connections):
        if not isinstance(conn, dict):
            raise DataLoadError(f"Connection #{index} must be an object")
        for key in ("source", "dest", "line"):
            if not isinstance(conn.get(key), str):
                raise DataLoadError(f"Connection #{index} has an invalid '{key}'")
        distance = conn.get("distance")
        if isinstance(distance, bool) or not isinstance(distance, (int, float)) or distance < 0:
            raise DataLoadError(f"Connection #{index} has an invalid 'distance'")


def load_subway_data(path):
    """Load and validate the subway dataset from a JSON file.

    Args:
        path: path of the JSON file to read.

    Returns:
        dict: the JSON content with the keys 'stations' and 'connections'.

    Raises:
        DataLoadError: if the file is missing, not valid JSON, or malformed.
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

    _validate_structure(data)
    return data
