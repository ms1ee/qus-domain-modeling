"""
Data loading utilities for the Beijing Subway fare calculation system.

The subway network dataset is stored in ``subway_data.json`` located next to
this module. ``DATA_FILE_PATH`` is resolved from the location of this file, so
the data can be loaded correctly from any working directory.
"""

from __future__ import annotations

import json
import os

# Absolute path of src/subway_data.json, independent of the working directory.
DATA_FILE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "subway_data.json")


def load_subway_data(path: str = DATA_FILE_PATH) -> dict:
    """Load and minimally validate the subway dataset.

    Args:
        path: Path of the JSON file to read.

    Returns:
        The parsed JSON content as a dictionary with the keys
        ``"stations"`` and ``"connections"``.

    Raises:
        OSError: If the file cannot be read.
        ValueError: If the JSON is malformed or has an invalid structure.
    """
    with open(path, "r", encoding="utf-8") as handle:
        data = json.load(handle)

    if not isinstance(data, dict):
        raise ValueError("subway data must be a JSON object")
    if not isinstance(data.get("stations"), list):
        raise ValueError("subway data must contain a 'stations' list")
    if not isinstance(data.get("connections"), list):
        raise ValueError("subway data must contain a 'connections' list")
    return data
