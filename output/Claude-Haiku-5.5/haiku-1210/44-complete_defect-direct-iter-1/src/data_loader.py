"""Loading of the Beijing Subway network dataset (subway_data.json)."""

import json
import os

# Absolute path of the bundled dataset, valid regardless of the working directory.
DATA_FILE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "subway_data.json")


class DataLoadError(Exception):
    """Raised when the subway dataset cannot be read or has an invalid structure."""


def load_subway_data(path):
    """Load and validate the subway dataset.

    Args:
        path: Path of the JSON file to read.

    Returns:
        dict: The JSON content, with "stations" and "connections" lists.

    Raises:
        DataLoadError: If the file is missing, unreadable, or malformed.
    """
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except FileNotFoundError as exc:
        raise DataLoadError(f"Subway data file not found: {path}") from exc
    except json.JSONDecodeError as exc:
        raise DataLoadError(f"Subway data file is not valid JSON: {path} ({exc})") from exc
    except OSError as exc:
        raise DataLoadError(f"Cannot read subway data file: {path} ({exc})") from exc

    _validate_structure(data)
    return data


def save_subway_data(data, path):
    """Write dataset content back to a JSON file.

    Args:
        data: dict with "stations" and "connections" lists.
        path: Destination file path.

    Raises:
        DataLoadError: If the file cannot be written.
    """
    try:
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(data, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
    except OSError as exc:
        raise DataLoadError(f"Cannot write subway data file: {path} ({exc})") from exc


def _is_number(value):
    """Return True for int/float values (booleans excluded)."""
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _validate_structure(data):
    """Check the basic shape of the dataset.

    Raises:
        DataLoadError: On any structural problem.
    """
    if not isinstance(data, dict):
        raise DataLoadError("Subway data root must be a JSON object")

    stations = data.get("stations")
    connections = data.get("connections")
    if not isinstance(stations, list):
        raise DataLoadError("Subway data must contain a 'stations' list")
    if not isinstance(connections, list):
        raise DataLoadError("Subway data must contain a 'connections' list")

    for index, station in enumerate(stations):
        if not isinstance(station, dict):
            raise DataLoadError(f"Station entry #{index} is not an object")
        name = station.get("name")
        if not isinstance(name, str) or not name.strip():
            raise DataLoadError(f"Station entry #{index} has no valid 'name'")
        lines = station.get("lines", [])
        if not isinstance(lines, list) or not all(isinstance(x, str) for x in lines):
            raise DataLoadError(f"Station '{name}' has invalid 'lines'")

    for index, conn in enumerate(connections):
        if not isinstance(conn, dict):
            raise DataLoadError(f"Connection entry #{index} is not an object")
        for key in ("source", "dest", "line"):
            if not isinstance(conn.get(key), str):
                raise DataLoadError(f"Connection entry #{index} has invalid '{key}'")
        if not _is_number(conn.get("distance")):
            raise DataLoadError(f"Connection entry #{index} has invalid 'distance'")
