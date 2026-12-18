"""Loading of the Beijing Subway dataset from the JSON data file.

The dataset file ``subway_data.json`` lives next to this module, so the
default path works regardless of the current working directory.

Expected structure::

    {"stations": [{"name": str, "lines": [str]}],
     "connections": [{"source": str, "dest": str, "distance": int, "line": str}]}
"""

from __future__ import annotations

import json
import os
from typing import Any, Dict

DATA_FILE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "subway_data.json")


class DataLoadError(Exception):
    """Raised when the subway dataset cannot be read or is malformed."""


def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _validate(data: Any) -> None:
    """Validate the basic structure of the loaded dataset."""
    if not isinstance(data, dict):
        raise DataLoadError("Top-level JSON value must be an object")

    stations = data.get("stations")
    if not isinstance(stations, list):
        raise DataLoadError("'stations' must be a list")
    for index, station in enumerate(stations):
        if not isinstance(station, dict):
            raise DataLoadError(f"stations[{index}] must be an object")
        if not isinstance(station.get("name"), str) or not station["name"].strip():
            raise DataLoadError(f"stations[{index}].name must be a non-empty string")
        lines = station.get("lines", [])
        if not isinstance(lines, list) or not all(isinstance(x, str) for x in lines):
            raise DataLoadError(f"stations[{index}].lines must be a list of strings")

    connections = data.get("connections")
    if not isinstance(connections, list):
        raise DataLoadError("'connections' must be a list")
    for index, conn in enumerate(connections):
        if not isinstance(conn, dict):
            raise DataLoadError(f"connections[{index}] must be an object")
        for key in ("source", "dest", "line"):
            if not isinstance(conn.get(key), str):
                raise DataLoadError(f"connections[{index}].{key} must be a string")
        if not _is_number(conn.get("distance")) or conn["distance"] < 0:
            raise DataLoadError(f"connections[{index}].distance must be a non-negative number")


def load_subway_data(path: str = DATA_FILE_PATH) -> Dict[str, Any]:
    """Load and validate the subway dataset.

    Args:
        path: Path of the JSON file. Defaults to ``src/subway_data.json``.

    Returns:
        The JSON content of the file as a dictionary.

    Raises:
        DataLoadError: If the file is missing, unreadable or malformed.
    """
    path = os.fspath(path)
    if not os.path.isfile(path):
        raise DataLoadError(f"Subway data file not found: {path}")
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except json.JSONDecodeError as exc:
        raise DataLoadError(f"Subway data file is not valid JSON: {exc}") from exc
    except OSError as exc:
        raise DataLoadError(f"Cannot read subway data file: {exc}") from exc

    _validate(data)
    return data
