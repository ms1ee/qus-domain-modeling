"""Loading and validation of the Beijing Subway dataset.

The dataset lives in ``src/subway_data.json`` and has the structure::

    {"stations": [{"name": str, "lines": [str]}],
     "connections": [{"source": str, "dest": str, "distance": int, "line": str}]}
"""

import json
import os
from typing import Any, Dict

# Absolute path of the bundled dataset, valid regardless of the working directory.
DATA_FILE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "subway_data.json")


def validate_subway_data(data: Any) -> None:
    """Check the structure of a subway dataset.

    Raises:
        ValueError: if the structure or field types do not match the expected format.
    """
    if not isinstance(data, dict):
        raise ValueError("Subway data must be a JSON object")

    stations = data.get("stations")
    connections = data.get("connections")
    if not isinstance(stations, list):
        raise ValueError("Subway data must contain a 'stations' list")
    if not isinstance(connections, list):
        raise ValueError("Subway data must contain a 'connections' list")

    for index, station in enumerate(stations):
        if not isinstance(station, dict):
            raise ValueError(f"Invalid station entry at index {index}")
        name = station.get("name")
        if not isinstance(name, str) or not name.strip():
            raise ValueError(f"Station entry at index {index} has an invalid name")
        lines = station.get("lines")
        if not isinstance(lines, list) or not all(isinstance(item, str) for item in lines):
            raise ValueError(f"Station '{name}' has an invalid 'lines' list")

    for index, connection in enumerate(connections):
        if not isinstance(connection, dict):
            raise ValueError(f"Invalid connection entry at index {index}")
        for key in ("source", "dest", "line"):
            if not isinstance(connection.get(key), str):
                raise ValueError(f"Connection at index {index} has an invalid '{key}'")
        distance = connection.get("distance")
        if not isinstance(distance, (int, float)) or isinstance(distance, bool):
            raise ValueError(f"Connection at index {index} has an invalid 'distance'")


def load_subway_data(path: str = DATA_FILE_PATH) -> Dict[str, Any]:
    """Load and validate the subway dataset from a JSON file.

    Args:
        path: path of the JSON file (defaults to the bundled dataset).

    Returns:
        The parsed JSON content as a dictionary.

    Raises:
        FileNotFoundError: if the file does not exist.
        ValueError: if the JSON is malformed or fails validation.
    """
    if not os.path.isfile(path):
        raise FileNotFoundError(f"Subway data file not found: {path}")
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except json.JSONDecodeError as exc:
        raise ValueError(f"Subway data file is not valid JSON: {exc}") from exc
    validate_subway_data(data)
    return data


def save_subway_data(data: Dict[str, Any], path: str = DATA_FILE_PATH) -> None:
    """Write the dataset to a JSON file atomically.

    Args:
        data: dataset dictionary following the documented structure.
        path: destination file path.
    """
    validate_subway_data(data)
    temp_path = path + ".tmp"
    with open(temp_path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, ensure_ascii=False, indent=2)
        handle.write("\n")
    os.replace(temp_path, path)
