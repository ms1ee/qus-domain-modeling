"""Loading of the Beijing Subway dataset (subway_data.json)."""

import json
import os

# Absolute path of the dataset file. It is resolved relative to this module,
# so it stays valid regardless of the current working directory.
DATA_FILE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "subway_data.json")


class DataLoadError(Exception):
    """Raised when the decoded dataset does not have the expected structure."""


def _validate_structure(data):
    """Check the minimal schema required by the rest of the program.

    Only the top-level keys and the fields used to build the network are
    checked; additional fields in the file are tolerated.

    Raises:
        DataLoadError: if the structure is invalid.
    """
    if not isinstance(data, dict):
        raise DataLoadError("Top-level JSON value must be an object")
    if not isinstance(data.get("stations"), list):
        raise DataLoadError("'stations' must be a list")
    if not isinstance(data.get("connections"), list):
        raise DataLoadError("'connections' must be a list")

    for index, station in enumerate(data["stations"]):
        if not isinstance(station, dict) or "name" not in station:
            raise DataLoadError(f"Station #{index} must be an object with a 'name'")

    for index, conn in enumerate(data["connections"]):
        if not isinstance(conn, dict):
            raise DataLoadError(f"Connection #{index} must be an object")
        for key in ("source", "dest", "distance", "line"):
            if key not in conn:
                raise DataLoadError(f"Connection #{index} is missing '{key}'")


def load_subway_data(path):
    """Load and validate the subway dataset from a JSON file.

    Args:
        path: path of the JSON file to read.

    Returns:
        dict: the JSON content with the keys 'stations' and 'connections'.

    Raises:
        FileNotFoundError: if the file does not exist.
        json.JSONDecodeError: if the file is not valid JSON.
        DataLoadError: if the decoded content has an invalid structure.
    """
    with open(path, "r", encoding="utf-8") as handle:
        data = json.load(handle)
    _validate_structure(data)
    return data
