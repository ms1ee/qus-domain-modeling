"""
Data loading utilities for the Beijing Subway network.

The network dataset lives in ``subway_data.json`` next to this module, so the
path resolves correctly regardless of the current working directory.
"""

import json
import os

# Absolute path of the bundled dataset, valid from any working directory.
DATA_FILE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "subway_data.json")

_REQUIRED_KEYS = ("stations", "connections")


def load_subway_data(path=DATA_FILE_PATH):
    """
    Load and minimally validate the subway dataset.

    Args:
        path: Path of the JSON file. Defaults to ``DATA_FILE_PATH``.

    Returns:
        dict: The JSON content, with ``"stations"`` and ``"connections"`` lists.

    Raises:
        FileNotFoundError: If the file does not exist.
        ValueError: If the JSON is malformed or lacks the required structure.
    """
    file_path = DATA_FILE_PATH if path is None else os.fspath(path)

    if not os.path.isfile(file_path):
        raise FileNotFoundError(f"subway data file not found: {file_path}")

    with open(file_path, "r", encoding="utf-8") as handle:
        try:
            data = json.load(handle)
        except json.JSONDecodeError as exc:
            raise ValueError(f"invalid JSON in {file_path}: {exc}") from exc

    if not isinstance(data, dict):
        raise ValueError("subway data must be a JSON object")

    for key in _REQUIRED_KEYS:
        if key not in data or not isinstance(data[key], list):
            raise ValueError(f"subway data is missing the list '{key}'")

    return data
