"""Data loading utilities for the Beijing Subway network.

The network dataset lives in ``subway_data.json`` next to this module.
``DATA_FILE_PATH`` is resolved relative to this file so the program works
from any working directory.
"""

import json
import os

_THIS_DIR = os.path.dirname(os.path.abspath(__file__))

# Absolute path of src/subway_data.json, valid from any working directory.
DATA_FILE_PATH = os.path.join(_THIS_DIR, "subway_data.json")


def load_subway_data(path=None):
    """Load the subway dataset from a JSON file.

    Args:
        path: Path to the JSON file. Defaults to ``DATA_FILE_PATH``.

    Returns:
        dict: The JSON content of the file, always containing the keys
        ``stations`` and ``connections`` (defaulting to empty lists).

    Raises:
        OSError: If the file cannot be read.
        json.JSONDecodeError: If the file is not valid JSON.
        ValueError: If the top-level JSON value is not an object.
    """
    if path is None:
        path = DATA_FILE_PATH
    with open(path, "r", encoding="utf-8") as handle:
        data = json.load(handle)
    if not isinstance(data, dict):
        raise ValueError("subway data must be a JSON object")
    data.setdefault("stations", [])
    data.setdefault("connections", [])
    return data
