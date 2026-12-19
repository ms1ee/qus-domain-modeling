"""Data loading utilities for the Beijing Subway network.

The network dataset is stored in ``subway_data.json`` next to this module.
Its expected structure is::

    {
      "stations":    [{"name": str, "lines": [str]}],
      "connections": [{"source": str, "dest": str,
                       "distance": int (meters), "line": str}]
    }
"""
from __future__ import annotations

import json
import os
from typing import Any, Dict

# Absolute path of src/subway_data.json, valid from any working directory.
DATA_FILE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "subway_data.json")


class DataLoadError(ValueError):
    """Raised when the subway data file has an invalid structure."""


def _is_number(value: Any) -> bool:
    """Return True if value is an int or float (booleans are rejected)."""
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _validate_structure(data: Any) -> None:
    """Check the top-level structure of the loaded JSON document.

    Raises:
        DataLoadError: if the document does not match the expected schema.
    """
    if not isinstance(data, dict):
        raise DataLoadError("top-level JSON value must be an object")

    stations = data.get("stations")
    if not isinstance(stations, list):
        raise DataLoadError("'stations' must be a list")
    for index, station in enumerate(stations):
        if not isinstance(station, dict) or not isinstance(station.get("name"), str):
            raise DataLoadError(f"station entry #{index} must contain a string 'name'")
        lines = station.get("lines", [])
        if not isinstance(lines, list) or not all(isinstance(item, str) for item in lines):
            raise DataLoadError(f"station {station['name']!r} has an invalid 'lines' list")

    connections = data.get("connections")
    if not isinstance(connections, list):
        raise DataLoadError("'connections' must be a list")
    for index, conn in enumerate(connections):
        if not isinstance(conn, dict):
            raise DataLoadError(f"connection entry #{index} must be an object")
        for key in ("source", "dest", "line"):
            if not isinstance(conn.get(key), str):
                raise DataLoadError(f"connection entry #{index} must contain a string '{key}'")
        if not _is_number(conn.get("distance")):
            raise DataLoadError(f"connection entry #{index} must contain a numeric 'distance'")


def load_subway_data(path=DATA_FILE_PATH) -> Dict[str, Any]:
    """Load and validate the subway dataset from a JSON file.

    Args:
        path: Path of the JSON file. Defaults to ``DATA_FILE_PATH``.

    Returns:
        The JSON content of the file as a dictionary.

    Raises:
        OSError: if the file cannot be read.
        ValueError: if the file is not valid JSON (json.JSONDecodeError).
        DataLoadError: if the JSON structure does not match the schema.
    """
    with open(path, "r", encoding="utf-8") as handle:
        data = json.load(handle)
    _validate_structure(data)
    return data
