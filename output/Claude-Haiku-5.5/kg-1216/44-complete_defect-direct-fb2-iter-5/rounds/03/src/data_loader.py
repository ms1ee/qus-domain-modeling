"""Loading and saving of the Beijing Subway dataset (subway_data.json).

The dataset has the structure:
    {"stations": [{"name": str, "lines": [str]}],
     "connections": [{"source": str, "dest": str, "distance": int, "line": str}]}
"""

import json
import os
from typing import Any, Dict

# Absolute path of src/subway_data.json, valid regardless of the working directory.
DATA_FILE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "subway_data.json")


def _is_number(value: Any) -> bool:
    """Return True if value is an int or float (bools are rejected)."""
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def validate_subway_data(data: Any) -> None:
    """Validate the structure of a subway dataset.

    Raises:
        ValueError: if the structure does not match the expected schema.
    """
    if not isinstance(data, dict):
        raise ValueError("Subway data must be a JSON object")
    for key in ("stations", "connections"):
        if key not in data or not isinstance(data[key], list):
            raise ValueError(f"Subway data must contain a list named '{key}'")

    for index, station in enumerate(data["stations"]):
        if not isinstance(station, dict):
            raise ValueError(f"Station entry #{index} must be an object")
        if not isinstance(station.get("name"), str) or not station.get("name"):
            raise ValueError(f"Station entry #{index} has no valid 'name'")
        lines = station.get("lines", [])
        if not isinstance(lines, list) or not all(isinstance(x, str) for x in lines):
            raise ValueError(f"Station '{station['name']}' has invalid 'lines'")

    for index, conn in enumerate(data["connections"]):
        if not isinstance(conn, dict):
            raise ValueError(f"Connection entry #{index} must be an object")
        for field_name in ("source", "dest", "line"):
            if not isinstance(conn.get(field_name), str):
                raise ValueError(f"Connection entry #{index} has invalid '{field_name}'")
        if not _is_number(conn.get("distance")):
            raise ValueError(f"Connection entry #{index} has invalid 'distance'")


def load_subway_data(path: str = DATA_FILE_PATH) -> Dict[str, Any]:
    """Load and validate the subway dataset from a JSON file.

    Args:
        path: Path to the JSON file. Defaults to src/subway_data.json.

    Returns:
        The JSON content of the file as a dictionary.

    Raises:
        OSError: if the file cannot be read.
        ValueError: if the JSON is invalid or does not match the schema.
    """
    try:
        with open(path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
    except json.JSONDecodeError as exc:
        raise ValueError(f"Invalid JSON in subway data file '{path}': {exc}") from exc
    validate_subway_data(data)
    return data


def save_subway_data(data: Dict[str, Any], path: str = DATA_FILE_PATH) -> None:
    """Validate and write the subway dataset to a JSON file.

    Args:
        data: Dataset dictionary following the subway data schema.
        path: Destination file path.

    Raises:
        ValueError: if the data does not match the schema.
        OSError: if the file cannot be written.
    """
    validate_subway_data(data)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=2)
        fh.write("\n")
