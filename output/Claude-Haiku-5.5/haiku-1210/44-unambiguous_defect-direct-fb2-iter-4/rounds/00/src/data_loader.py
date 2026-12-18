"""Loading and saving of the Beijing Subway network dataset (subway_data.json).

The dataset has the form:
    {"stations": [{"name": str, "lines": [str]}],
     "connections": [{"source": str, "dest": str, "distance": int, "line": str}]}
"""

import json
import os

_MODULE_DIR = os.path.dirname(os.path.abspath(__file__))

# Absolute path of src/subway_data.json, valid from any working directory.
DATA_FILE_PATH = os.path.join(_MODULE_DIR, "subway_data.json")


def validate_subway_data(data):
    """Check the top-level structure of a subway dataset.

    Args:
        data: Parsed JSON object.

    Returns:
        The same ``data`` object if it is structurally valid.

    Raises:
        ValueError: If required keys or fields are missing or malformed.
    """
    if not isinstance(data, dict):
        raise ValueError("Subway data must be a JSON object")
    for key in ("stations", "connections"):
        if key not in data or not isinstance(data[key], list):
            raise ValueError(f"Subway data is missing the list '{key}'")
    for station in data["stations"]:
        if not isinstance(station, dict) or "name" not in station:
            raise ValueError("Each station entry must be an object with a 'name'")
        if "lines" in station and not isinstance(station["lines"], list):
            raise ValueError(f"Station '{station['name']}' has invalid 'lines'")
    for conn in data["connections"]:
        if not isinstance(conn, dict):
            raise ValueError("Each connection entry must be an object")
        for key in ("source", "dest", "distance", "line"):
            if key not in conn:
                raise ValueError(f"Connection entry is missing field '{key}': {conn}")
    return data


def load_subway_data(path=None):
    """Load the subway dataset from a JSON file.

    Args:
        path: Path to the JSON file. Defaults to ``DATA_FILE_PATH``.

    Returns:
        dict: The JSON content of the file.

    Raises:
        OSError: If the file cannot be read.
        ValueError: If the JSON is invalid or malformed.
    """
    if path is None:
        path = DATA_FILE_PATH
    with open(path, "r", encoding="utf-8") as fh:
        data = json.load(fh)
    return validate_subway_data(data)


def save_subway_data(data, path=None):
    """Write the subway dataset back to a JSON file.

    Args:
        data: Dataset dictionary in the standard format.
        path: Destination path. Defaults to ``DATA_FILE_PATH``.
    """
    if path is None:
        path = DATA_FILE_PATH
    validate_subway_data(data)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=2)
        fh.write("\n")
