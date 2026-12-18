"""Loading and saving of the Beijing Subway network dataset.

The dataset lives in ``subway_data.json`` next to this module. Its structure is:

    {"stations": [{"name": str, "lines": [str]}],
     "connections": [{"source": str, "dest": str, "distance": int, "line": str}]}
"""

import json
import os

DATA_FILE_PATH = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "subway_data.json"
)


class DataLoadError(Exception):
    """Raised when the subway dataset cannot be read or is malformed."""


def validate_subway_data(data):
    """Check the structure of a subway dataset dictionary.

    Returns the same dictionary on success, raises DataLoadError otherwise.
    """
    if not isinstance(data, dict):
        raise DataLoadError("subway data must be a JSON object")

    for key in ("stations", "connections"):
        if not isinstance(data.get(key), list):
            raise DataLoadError(f"subway data field '{key}' must be a list")

    for index, station in enumerate(data["stations"]):
        if not isinstance(station, dict) or not isinstance(station.get("name"), str):
            raise DataLoadError(f"station entry #{index} must contain a string 'name'")
        lines = station.get("lines", [])
        if not isinstance(lines, list) or not all(isinstance(item, str) for item in lines):
            raise DataLoadError(f"station '{station.get('name')}' has invalid 'lines'")

    for index, connection in enumerate(data["connections"]):
        if not isinstance(connection, dict):
            raise DataLoadError(f"connection entry #{index} must be an object")
        for key in ("source", "dest", "line"):
            if not isinstance(connection.get(key), str):
                raise DataLoadError(f"connection entry #{index} must contain string '{key}'")
        distance = connection.get("distance")
        if isinstance(distance, bool) or not isinstance(distance, (int, float)):
            raise DataLoadError(f"connection entry #{index} must contain numeric 'distance'")

    return data


def load_subway_data(path=DATA_FILE_PATH):
    """Load and validate the subway dataset JSON file. Returns the parsed dict."""
    if not os.path.isfile(path):
        raise DataLoadError(f"subway data file not found: {path}")
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except json.JSONDecodeError as exc:
        raise DataLoadError(f"subway data file is not valid JSON: {exc}") from exc
    except OSError as exc:
        raise DataLoadError(f"cannot read subway data file: {exc}") from exc
    return validate_subway_data(data)


def save_subway_data(data, path=DATA_FILE_PATH):
    """Validate and write the dataset dictionary to a JSON file."""
    validate_subway_data(data)
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, ensure_ascii=False, indent=2)
        handle.write("\n")
    return path
