"""Loading and saving of the Beijing Subway network dataset.

The dataset lives in ``subway_data.json`` next to this module. The path is
resolved from the location of this file, so the program works from any
working directory.
"""

import json
import os

DATA_FILE_PATH = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "subway_data.json"
)


class DataLoadError(Exception):
    """Raised when the subway dataset cannot be read or is malformed."""


def _is_number(value):
    """Return True for int/float values that are not booleans."""
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _validate(data):
    """Validate the structure of the loaded dataset.

    Raises:
        DataLoadError: if the structure does not match the expected schema.
    """
    if not isinstance(data, dict):
        raise DataLoadError("Subway data root must be a JSON object")

    stations = data.get("stations")
    if not isinstance(stations, list):
        raise DataLoadError("Subway data must contain a 'stations' list")
    for index, station in enumerate(stations):
        if not isinstance(station, dict):
            raise DataLoadError(f"Station entry #{index} is not an object")
        if not isinstance(station.get("name"), str) or not station["name"].strip():
            raise DataLoadError(f"Station entry #{index} has no valid 'name'")
        lines = station.get("lines", [])
        if not isinstance(lines, list) or not all(isinstance(x, str) for x in lines):
            raise DataLoadError(f"Station '{station['name']}' has invalid 'lines'")

    connections = data.get("connections")
    if not isinstance(connections, list):
        raise DataLoadError("Subway data must contain a 'connections' list")
    for index, conn in enumerate(connections):
        if not isinstance(conn, dict):
            raise DataLoadError(f"Connection entry #{index} is not an object")
        for key in ("source", "dest", "line"):
            if not isinstance(conn.get(key), str):
                raise DataLoadError(f"Connection entry #{index} has invalid '{key}'")
        if not _is_number(conn.get("distance")):
            raise DataLoadError(f"Connection entry #{index} has invalid 'distance'")
        if conn["distance"] < 0:
            raise DataLoadError(f"Connection entry #{index} has negative 'distance'")


def load_subway_data(path=DATA_FILE_PATH):
    """Load and validate the subway dataset.

    Args:
        path: path of the JSON file (defaults to ``DATA_FILE_PATH``).

    Returns:
        dict: the JSON content of the file.

    Raises:
        DataLoadError: if the file is missing, not valid JSON or malformed.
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
    """Write the dataset dictionary to a JSON file.

    Args:
        data: dataset in the ``{"stations": ..., "connections": ...}`` schema.
        path: destination file path.

    Raises:
        OSError: if the file cannot be written.
    """
    if path is None:
        path = DATA_FILE_PATH
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, ensure_ascii=False, indent=2)
        handle.write("\n")
