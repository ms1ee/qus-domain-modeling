"""Loading of the Beijing Subway network dataset.

The dataset lives in ``subway_data.json`` next to this module. The path is
resolved from this file's location, so the program works from any working
directory.
"""

import json
import os

# Absolute path of src/subway_data.json, valid regardless of the current directory.
DATA_FILE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "subway_data.json")


def load_subway_data(path=DATA_FILE_PATH):
    """Load and return the JSON content of the subway dataset.

    Args:
        path: path of the JSON file (defaults to DATA_FILE_PATH).

    Returns:
        dict with the keys "stations" and "connections".

    Raises:
        OSError: if the file cannot be read.
        ValueError: if the file is not valid JSON.
    """
    with open(path, "r", encoding="utf-8") as handle:
        return json.load(handle)
