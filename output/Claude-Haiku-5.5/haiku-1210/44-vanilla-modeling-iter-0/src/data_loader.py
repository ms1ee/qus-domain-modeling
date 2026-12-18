"""Loading of the Beijing Subway dataset from the JSON data file.

The data file is expected to have the structure:
    {"stations": [{"name": str, "lines": [str]}],
     "connections": [{"source": str, "dest": str, "distance": int, "line": str}]}
"""
import json
import os

# Absolute path of src/subway_data.json, valid regardless of the working directory.
DATA_FILE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "subway_data.json")


def load_subway_data(path: str) -> dict:
    """Read the subway dataset JSON file and return its content as a dict.

    Args:
        path: Path to the JSON data file.

    Returns:
        The parsed JSON object.

    Raises:
        OSError: If the file cannot be read.
        ValueError: If the JSON is malformed or the top-level value is not an object.
    """
    with open(path, "r", encoding="utf-8") as handle:
        data = json.load(handle)
    if not isinstance(data, dict):
        raise ValueError("Subway data must be a JSON object at the top level")
    return data
