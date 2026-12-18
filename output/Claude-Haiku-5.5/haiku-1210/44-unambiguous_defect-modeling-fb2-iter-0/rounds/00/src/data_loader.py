"""Loading of the Beijing Subway network dataset stored in subway_data.json."""
from __future__ import annotations

import json
import os
from typing import Any

# Absolute path of src/subway_data.json, valid regardless of the working directory.
DATA_FILE_PATH: str = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "subway_data.json"
)

_STATION_KEYS = ("name", "lines")
_CONNECTION_KEYS = ("source", "dest", "distance", "line")


class DataLoadError(Exception):
    """Raised when the subway dataset is missing, unreadable or malformed."""


def load_subway_data(path: str) -> dict:
    """Load and validate the subway dataset.

    Args:
        path: Path of the JSON file to read.

    Returns:
        The JSON content as a dictionary with the keys "stations" and "connections".

    Raises:
        DataLoadError: If the file cannot be read, is not valid JSON, or does
            not follow the expected structure.
    """
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except FileNotFoundError as exc:
        raise DataLoadError(f"data file not found: {path}") from exc
    except json.JSONDecodeError as exc:
        raise DataLoadError(f"invalid JSON in {path}: {exc}") from exc
    except OSError as exc:
        raise DataLoadError(f"cannot read data file {path}: {exc}") from exc

    _validate(data)
    return data


def _validate(data: Any) -> None:
    """Check the top-level structure and the required fields of every entry."""
    if not isinstance(data, dict):
        raise DataLoadError("dataset root must be a JSON object")

    stations = data.get("stations")
    connections = data.get("connections")
    if not isinstance(stations, list):
        raise DataLoadError("'stations' must be a list")
    if not isinstance(connections, list):
        raise DataLoadError("'connections' must be a list")

    for index, entry in enumerate(stations):
        if not isinstance(entry, dict) or any(k not in entry for k in _STATION_KEYS):
            raise DataLoadError(f"station entry #{index} is malformed")
        if not isinstance(entry["name"], str) or not entry["name"].strip():
            raise DataLoadError(f"station entry #{index} has an invalid name")
        if not isinstance(entry["lines"], list):
            raise DataLoadError(f"station entry #{index} has an invalid 'lines' field")

    for index, conn in enumerate(connections):
        if not isinstance(conn, dict) or any(k not in conn for k in _CONNECTION_KEYS):
            raise DataLoadError(f"connection entry #{index} is malformed")
        if not isinstance(conn["source"], str) or not isinstance(conn["dest"], str):
            raise DataLoadError(f"connection entry #{index} has invalid station names")
        if not isinstance(conn["line"], str):
            raise DataLoadError(f"connection entry #{index} has an invalid line name")
        distance = conn["distance"]
        if isinstance(distance, bool) or not isinstance(distance, (int, float)):
            raise DataLoadError(f"connection entry #{index} has a non-numeric distance")
