"""Data loading utilities for the Beijing Subway dataset.

The dataset is stored in ``subway_data.json`` located in the same directory
as this module. Its structure is::

    {"stations":    [{"name": str, "lines": [str]}],
     "connections": [{"source": str, "dest": str, "distance": int, "line": str}]}
"""

import json
import os

DATA_FILE_PATH = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "subway_data.json"
)


class DataLoadError(ValueError):
    """Raised when the subway dataset content is malformed."""


def validate_subway_data(data):
    """Validate the basic structure of the subway dataset.

    Args:
        data: The object produced by ``json.load``.

    Returns:
        True if the structure is valid.

    Raises:
        DataLoadError: If the structure is invalid.
    """
    if not isinstance(data, dict):
        raise DataLoadError("Subway data must be a JSON object")
    for key in ("stations", "connections"):
        if not isinstance(data.get(key), list):
            raise DataLoadError(f"Subway data field '{key}' must be a list")
    for index, record in enumerate(data["stations"]):
        if not isinstance(record, dict) or not isinstance(record.get("name"), str):
            raise DataLoadError(f"Station record #{index} is malformed")
    required = ("source", "dest", "distance", "line")
    for index, record in enumerate(data["connections"]):
        if not isinstance(record, dict) or any(k not in record for k in required):
            raise DataLoadError(f"Connection record #{index} is malformed")
    return True


def load_subway_data(path=DATA_FILE_PATH):
    """Load the subway dataset from a JSON file.

    Args:
        path: Path of the JSON file. Defaults to ``DATA_FILE_PATH``.

    Returns:
        The JSON content of the file as a dictionary.

    Raises:
        FileNotFoundError: If the file does not exist.
        DataLoadError: If the file is not valid JSON or has a malformed structure.
        OSError: If the file cannot be read.
    """
    if path is None:
        path = DATA_FILE_PATH
    with open(path, "r", encoding="utf-8") as handle:
        try:
            data = json.load(handle)
        except json.JSONDecodeError as exc:
            raise DataLoadError(f"Subway data file is not valid JSON: {exc}") from exc
    validate_subway_data(data)
    return data
