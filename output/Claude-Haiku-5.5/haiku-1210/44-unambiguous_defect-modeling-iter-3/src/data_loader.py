"""Loads the Beijing Subway network dataset from ``subway_data.json``.

The dataset file lives next to this module, so the path is valid no matter
which directory the program is started from.
"""

from __future__ import annotations

import json
import os
from typing import Any, Dict

DATA_FILE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "subway_data.json")


class DataLoadError(ValueError):
    """Raised when the subway dataset is missing or structurally invalid."""


def load_subway_data(path: str = DATA_FILE_PATH) -> Dict[str, Any]:
    """Read the subway dataset and return its JSON content as a dictionary.

    Args:
        path: Location of the JSON file. Defaults to ``DATA_FILE_PATH``.

    Returns:
        The parsed JSON object with ``stations`` and ``connections`` lists.

    Raises:
        DataLoadError: If the file is missing, is not valid JSON, or does not
            match the expected structure.
    """
    path = os.fspath(path)
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except FileNotFoundError as exc:
        raise DataLoadError(f"subway data file not found: {path}") from exc
    except json.JSONDecodeError as exc:
        raise DataLoadError(f"subway data file is not valid JSON: {exc}") from exc
    except OSError as exc:
        raise DataLoadError(f"cannot read subway data file: {exc}") from exc

    _validate_structure(data)
    return data


def _validate_structure(data: Any) -> None:
    """Check that the loaded JSON has the expected top-level structure."""
    if not isinstance(data, dict):
        raise DataLoadError("subway data must be a JSON object")

    for key in ("stations", "connections"):
        if key not in data or not isinstance(data[key], list):
            raise DataLoadError(f"subway data must contain a list named '{key}'")

    for index, station in enumerate(data["stations"]):
        if not isinstance(station, dict) or "name" not in station:
            raise DataLoadError(f"station entry #{index} must be an object with a 'name'")

    required = ("source", "dest", "distance", "line")
    for index, conn in enumerate(data["connections"]):
        if not isinstance(conn, dict):
            raise DataLoadError(f"connection entry #{index} must be an object")
        missing = [field for field in required if field not in conn]
        if missing:
            raise DataLoadError(f"connection entry #{index} is missing fields: {', '.join(missing)}")
