"""Loading of the Beijing Subway dataset from subway_data.json.

The dataset has the structure:
    {"stations": [{"name": str, "lines": [str]}],
     "connections": [{"source": str, "dest": str, "distance": int, "line": str}]}
"""

import json
import os

# Absolute path of src/subway_data.json, valid regardless of the working directory.
DATA_FILE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "subway_data.json")

REQUIRED_LIST_FIELDS = ("stations", "connections")


def validate_subway_data(data):
    """Check the top-level structure of the loaded dataset.

    Args:
        data: The object produced by json.load.

    Returns:
        The same object if it is structurally valid.

    Raises:
        ValueError: If the structure is not the expected dictionary of lists.
    """
    if not isinstance(data, dict):
        raise ValueError("Subway data must be a JSON object")
    for field in REQUIRED_LIST_FIELDS:
        if field not in data or not isinstance(data[field], list):
            raise ValueError(f"Subway data is missing list field '{field}'")
    return data


def load_subway_data(path=DATA_FILE_PATH):
    """Load and validate the subway dataset.

    Args:
        path: Path of the JSON file. Defaults to DATA_FILE_PATH.

    Returns:
        dict: The JSON content of the file.

    Raises:
        OSError: If the file cannot be read.
        ValueError: If the JSON is malformed or structurally invalid.
    """
    with open(path, "r", encoding="utf-8") as handle:
        data = json.load(handle)
    return validate_subway_data(data)
