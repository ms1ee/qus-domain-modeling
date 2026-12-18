"""
Data loading utilities for the Beijing Subway network.

The network data lives in ``subway_data.json`` located next to this module,
so that it can be found regardless of the current working directory.
"""

import json
import os

_SRC_DIR = os.path.dirname(os.path.abspath(__file__))

# Absolute path of src/subway_data.json, valid from any working directory.
DATA_FILE_PATH = os.path.join(_SRC_DIR, "subway_data.json")


def load_subway_data(path=DATA_FILE_PATH):
    """
    Load the subway network dataset from a JSON file.

    Args:
        path: Path of the JSON file. Defaults to ``DATA_FILE_PATH``.

    Returns:
        dict: The JSON content, always containing the keys ``stations``
        and ``connections`` (missing keys are filled with empty lists).

    Raises:
        OSError: If the file cannot be read.
        json.JSONDecodeError: If the file is not valid JSON.
        ValueError: If the top-level JSON value is not an object.
    """
    with open(path, "r", encoding="utf-8") as handle:
        data = json.load(handle)
    if not isinstance(data, dict):
        raise ValueError("Subway data file must contain a JSON object at the top level")
    data.setdefault("stations", [])
    data.setdefault("connections", [])
    return data


def save_subway_data(data, path=DATA_FILE_PATH):
    """
    Persist the subway network dataset to a JSON file.

    Args:
        data: Dictionary with ``stations`` and ``connections`` keys.
        path: Destination path. Defaults to ``DATA_FILE_PATH``.

    Raises:
        OSError: If the file cannot be written.
    """
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, ensure_ascii=False, indent=2)
        handle.write("\n")
