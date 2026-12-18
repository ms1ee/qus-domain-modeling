"""Loading and structural validation of the Beijing Subway dataset.

The dataset lives in ``subway_data.json`` next to this module and has the form::

    {"stations": [{"name": str, "lines": [str]}],
     "connections": [{"source": str, "dest": str, "distance": int, "line": str}]}
"""

import json
import os

DATA_FILE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "subway_data.json")


class DataLoadError(ValueError):
    """Raised when the subway dataset cannot be read or has a malformed structure."""


def load_subway_data(path=DATA_FILE_PATH):
    """Read the subway dataset from ``path`` and return its JSON content as a dict.

    Raises DataLoadError if the file is missing, unreadable, not valid JSON,
    or does not follow the expected structure.
    """
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except FileNotFoundError as exc:
        raise DataLoadError(f"Subway data file not found: {path}") from exc
    except json.JSONDecodeError as exc:
        raise DataLoadError(f"Subway data file is not valid JSON: {exc}") from exc
    except OSError as exc:
        raise DataLoadError(f"Subway data file could not be read: {exc}") from exc
    validate_structure(data)
    return data


def validate_structure(data):
    """Check that ``data`` has the expected top-level shape. Raises DataLoadError."""
    if not isinstance(data, dict):
        raise DataLoadError("Subway data must be a JSON object")
    for key in ("stations", "connections"):
        if key not in data or not isinstance(data[key], list):
            raise DataLoadError(f"Subway data must contain a list named '{key}'")

    for index, entry in enumerate(data["stations"]):
        if not isinstance(entry, dict) or not isinstance(entry.get("name"), str):
            raise DataLoadError(f"Station entry #{index} must be an object with a string 'name'")
        lines = entry.get("lines", [])
        if not isinstance(lines, list) or not all(isinstance(item, str) for item in lines):
            raise DataLoadError(f"Station '{entry['name']}' must have a list of string 'lines'")

    for index, conn in enumerate(data["connections"]):
        if not isinstance(conn, dict):
            raise DataLoadError(f"Connection entry #{index} must be an object")
        for key in ("source", "dest", "distance", "line"):
            if key not in conn:
                raise DataLoadError(f"Connection entry #{index} is missing field '{key}'")
