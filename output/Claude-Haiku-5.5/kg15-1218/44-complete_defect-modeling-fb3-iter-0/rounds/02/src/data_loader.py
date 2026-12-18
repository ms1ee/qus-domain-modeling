"""
Data loading utilities for the Beijing Subway network.

The network dataset is stored in ``subway_data.json`` next to this module.
The file contains two top-level lists:

* ``stations``    - ``[{"name": str, "lines": [str]}]``
* ``connections`` - ``[{"source": str, "dest": str, "distance": int, "line": str}]``
  where ``distance`` is expressed in meters.
"""

import json
import os
from typing import Any, Dict

#: Absolute path of ``subway_data.json``; valid regardless of the working directory.
DATA_FILE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "subway_data.json")


def validate_structure(data: Any) -> None:
    """
    Verify that a loaded dataset has the structure expected by the system.

    Raises:
        ValueError: if the structure or a required field is missing or malformed.
    """
    if not isinstance(data, dict):
        raise ValueError("Subway data must be a JSON object")

    for key in ("stations", "connections"):
        if key not in data or not isinstance(data[key], list):
            raise ValueError(f"Subway data must contain a list named '{key}'")

    for index, station in enumerate(data["stations"]):
        if not isinstance(station, dict):
            raise ValueError(f"Station entry #{index} must be an object")
        if not isinstance(station.get("name"), str) or not station["name"].strip():
            raise ValueError(f"Station entry #{index} has an invalid 'name'")
        if not isinstance(station.get("lines", []), list):
            raise ValueError(f"Station '{station['name']}' has an invalid 'lines' value")

    required = ("source", "dest", "distance", "line")
    for index, conn in enumerate(data["connections"]):
        if not isinstance(conn, dict):
            raise ValueError(f"Connection entry #{index} must be an object")
        for field_name in required:
            if field_name not in conn:
                raise ValueError(f"Connection entry #{index} is missing '{field_name}'")
        if not isinstance(conn["distance"], (int, float)) or isinstance(conn["distance"], bool):
            raise ValueError(f"Connection entry #{index} has a non-numeric distance")


def load_subway_data(path: str = DATA_FILE_PATH) -> Dict[str, Any]:
    """
    Load the subway network dataset from a JSON file.

    Args:
        path: path to the JSON file (defaults to ``DATA_FILE_PATH``).

    Returns:
        The parsed JSON content as a dictionary.

    Raises:
        OSError: if the file cannot be read.
        ValueError: if the JSON is invalid or the structure is malformed.
    """
    with open(path, "r", encoding="utf-8") as fh:
        try:
            data = json.load(fh)
        except json.JSONDecodeError as exc:
            raise ValueError(f"Invalid JSON in '{path}': {exc}") from exc
    validate_structure(data)
    return data
