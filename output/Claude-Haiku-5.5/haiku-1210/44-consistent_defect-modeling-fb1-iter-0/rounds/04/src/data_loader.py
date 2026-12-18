"""
Data loading utilities for the Beijing Subway fare calculation system.

The raw network dataset is stored in ``subway_data.json`` located next to
this module, so it can be found regardless of the current working directory.
"""

import json
import os

# Absolute path of src/subway_data.json, valid from any working directory.
_THIS_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_FILE_PATH = os.path.join(_THIS_DIR, "subway_data.json")


def load_subway_data(path=DATA_FILE_PATH):
    """
    Load the raw subway dataset from a JSON file.

    Args:
        path: Path of the JSON file. Defaults to ``DATA_FILE_PATH``.

    Returns:
        dict: The JSON content of the file, exactly as stored.

    Raises:
        FileNotFoundError: If the file does not exist.
        json.JSONDecodeError: If the file is not valid JSON.
    """
    with open(path, "r", encoding="utf-8") as handle:
        return json.load(handle)
