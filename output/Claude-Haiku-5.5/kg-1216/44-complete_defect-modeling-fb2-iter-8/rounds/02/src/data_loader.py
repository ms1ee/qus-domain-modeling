"""Loading of the raw Beijing Subway dataset from the JSON data file."""

import json
import os
from typing import Any, Dict

# Absolute path of src/subway_data.json, valid regardless of the working directory.
DATA_FILE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "subway_data.json")


def _is_number(value: Any) -> bool:
    """Return True for int/float values, excluding booleans."""
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def load_subway_data(path: str) -> Dict[str, Any]:
    """Read and structurally validate the subway JSON file.

    Args:
        path: Path to the JSON data file.

    Returns:
        The parsed JSON content as a dict with keys "stations" and "connections".

    Raises:
        FileNotFoundError: If the file does not exist.
        ValueError: If the JSON is malformed or does not follow the expected schema.
    """
    with open(path, "r", encoding="utf-8") as fh:
        try:
            data = json.load(fh)
        except json.JSONDecodeError as exc:
            raise ValueError(f"invalid JSON in {path}: {exc}") from exc

    if not isinstance(data, dict):
        raise ValueError("subway data must be a JSON object")
    for key in ("stations", "connections"):
        if key not in data or not isinstance(data[key], list):
            raise ValueError(f"subway data must contain a list under '{key}'")

    for index, station in enumerate(data["stations"]):
        if (not isinstance(station, dict)
                or not isinstance(station.get("name"), str)
                or not isinstance(station.get("lines"), list)):
            raise ValueError(f"malformed station entry at index {index}")

    for index, conn in enumerate(data["connections"]):
        if (not isinstance(conn, dict)
                or not isinstance(conn.get("source"), str)
                or not isinstance(conn.get("dest"), str)
                or not isinstance(conn.get("line"), str)
                or not _is_number(conn.get("distance"))):
            raise ValueError(f"malformed connection entry at index {index}")

    return data
