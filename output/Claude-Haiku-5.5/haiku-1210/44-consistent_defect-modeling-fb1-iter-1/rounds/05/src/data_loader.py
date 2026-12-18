"""
Data loading utilities for the Beijing Subway fare calculation system.

The subway network is stored in ``subway_data.json`` located next to this
module. ``DATA_FILE_PATH`` is resolved from this module's location so that the
file can be found regardless of the current working directory.
"""

import json
import os

# Absolute path of the subway network data file (src/subway_data.json).
DATA_FILE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "subway_data.json")


def load_subway_data(path):
    """Load the subway network dataset from a JSON file.

    Args:
        path: Path of the JSON file to read.

    Returns:
        dict: The JSON content, expected to contain the keys
        ``"stations"`` and ``"connections"``.

    Raises:
        OSError: If the file cannot be read.
        ValueError: If the content is not valid JSON or does not have the
            expected structure.
    """
    with open(path, "r", encoding="utf-8") as handle:
        try:
            data = json.load(handle)
        except json.JSONDecodeError as exc:
            raise ValueError(f"Invalid JSON in subway data file '{path}': {exc}") from exc

    if not isinstance(data, dict):
        raise ValueError("Subway data must be a JSON object")
    if "stations" not in data or "connections" not in data:
        raise ValueError("Subway data must contain 'stations' and 'connections' keys")
    if not isinstance(data["stations"], list) or not isinstance(data["connections"], list):
        raise ValueError("'stations' and 'connections' must be lists")
    return data
