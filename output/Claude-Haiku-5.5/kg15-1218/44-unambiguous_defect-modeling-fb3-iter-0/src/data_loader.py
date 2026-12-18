"""
Data loading utilities for the Beijing Subway dataset.

The dataset lives in ``subway_data.json`` next to this module, so the path
resolves correctly regardless of the current working directory.
"""

import json
import os

DATA_FILE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "subway_data.json")


def load_subway_data(path=DATA_FILE_PATH):
    """
    Load the raw subway dataset from a JSON file.

    Args:
        path: Path to the JSON file. Defaults to ``DATA_FILE_PATH``.

    Returns:
        dict: The JSON content, expected to contain "stations" and "connections".

    Raises:
        OSError: If the file cannot be read.
        ValueError: If the file is not valid JSON or its top level is not an object.
    """
    with open(path, "r", encoding="utf-8") as handle:
        data = json.load(handle)
    if not isinstance(data, dict):
        raise ValueError(f"Subway data file '{path}' must contain a JSON object")
    return data
