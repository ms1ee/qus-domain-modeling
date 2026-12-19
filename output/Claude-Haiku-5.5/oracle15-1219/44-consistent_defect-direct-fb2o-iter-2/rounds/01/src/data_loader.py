"""Loading of the Beijing Subway dataset from subway_data.json.

The data file is located relative to this module, so it can be loaded from any
working directory.
"""
import json
import os

_MODULE_DIR = os.path.dirname(os.path.abspath(__file__))

# Absolute path of src/subway_data.json.
DATA_FILE_PATH = os.path.join(_MODULE_DIR, "subway_data.json")


def load_subway_data(path=None):
    """Load and return the JSON content of the subway dataset.

    Args:
        path: path of the JSON file; defaults to DATA_FILE_PATH.

    Returns:
        dict with keys "stations" and "connections".

    Raises:
        OSError: if the file cannot be read.
        ValueError: if the JSON is malformed or lacks the required keys.
    """
    if path is None:
        path = DATA_FILE_PATH
    with open(path, "r", encoding="utf-8") as fh:
        data = json.load(fh)
    if not isinstance(data, dict) or "stations" not in data or "connections" not in data:
        raise ValueError(f"Subway data file '{path}' must contain 'stations' and 'connections'")
    if not isinstance(data["stations"], list) or not isinstance(data["connections"], list):
        raise ValueError("'stations' and 'connections' must be lists")
    return data
