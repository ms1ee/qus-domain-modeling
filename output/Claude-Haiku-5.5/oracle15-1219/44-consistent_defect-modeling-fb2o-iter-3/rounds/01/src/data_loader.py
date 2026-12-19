"""
Data loading for the Beijing Subway network.

The network dataset lives in ``subway_data.json`` next to this module.
"""

import json
import os

# Absolute path of the dataset file, valid regardless of the working directory.
DATA_FILE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "subway_data.json")


def load_subway_data(path=DATA_FILE_PATH) -> dict:
    """
    Load the subway dataset from a JSON file.

    Args:
        path: Path of the JSON file to read.

    Returns:
        The decoded JSON content as a dictionary with the keys
        ``stations`` and ``connections`` (missing keys default to empty lists).

    Raises:
        OSError: If the file cannot be read.
        ValueError: If the file is not valid JSON or does not hold an object.
    """
    with open(path, "r", encoding="utf-8") as handle:
        try:
            data = json.load(handle)
        except json.JSONDecodeError as exc:
            raise ValueError(f"Invalid JSON in subway data file '{path}': {exc}") from exc

    if not isinstance(data, dict):
        raise ValueError("Subway data file must contain a JSON object at the top level")

    data.setdefault("stations", [])
    data.setdefault("connections", [])
    return data
