"""Loading of the Beijing Subway raw dataset (src/subway_data.json).

The data file is located relative to this module, so the program can be
started from any working directory.
"""

import json
import os

# Absolute path of src/subway_data.json, independent of the working directory.
DATA_FILE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "subway_data.json")


class DataLoadError(Exception):
    """Raised when the subway dataset cannot be read or has an invalid structure."""


def load_subway_data(path=DATA_FILE_PATH) -> dict:
    """Read the subway dataset JSON file and return its content as a dict.

    Args:
        path: Path of the JSON file. Defaults to DATA_FILE_PATH.

    Returns:
        The parsed JSON content with the keys "stations" and "connections".

    Raises:
        DataLoadError: If the file is missing, is not valid JSON, or does not
            match the expected structure.
    """
    if path is None:
        path = DATA_FILE_PATH
    try:
        with open(path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
    except FileNotFoundError as exc:
        raise DataLoadError(f"subway data file not found: {path}") from exc
    except json.JSONDecodeError as exc:
        raise DataLoadError(f"subway data file is not valid JSON: {exc}") from exc
    except OSError as exc:
        raise DataLoadError(f"cannot read subway data file: {exc}") from exc

    _validate(data)
    return data


def _validate(data) -> None:
    """Check that the loaded JSON has the structure described in the interface."""
    if not isinstance(data, dict):
        raise DataLoadError("top-level JSON value must be an object")

    stations = data.get("stations")
    connections = data.get("connections")
    if not isinstance(stations, list):
        raise DataLoadError("'stations' must be a list")
    if not isinstance(connections, list):
        raise DataLoadError("'connections' must be a list")

    for index, station in enumerate(stations):
        if not isinstance(station, dict):
            raise DataLoadError(f"station #{index} must be an object")
        name = station.get("name")
        if not isinstance(name, str) or not name.strip():
            raise DataLoadError(f"station #{index} has an invalid 'name'")
        lines = station.get("lines", [])
        if not isinstance(lines, list) or not all(isinstance(item, str) for item in lines):
            raise DataLoadError(f"station '{name}' has an invalid 'lines' list")

    for index, conn in enumerate(connections):
        if not isinstance(conn, dict):
            raise DataLoadError(f"connection #{index} must be an object")
        for key in ("source", "dest", "line"):
            if not isinstance(conn.get(key), str):
                raise DataLoadError(f"connection #{index} has an invalid '{key}'")
        distance = conn.get("distance")
        if not isinstance(distance, (int, float)) or isinstance(distance, bool):
            raise DataLoadError(f"connection #{index} has an invalid 'distance'")
