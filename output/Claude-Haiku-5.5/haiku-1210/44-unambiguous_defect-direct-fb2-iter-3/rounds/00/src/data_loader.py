"""Loading of the Beijing Subway network dataset.

The dataset lives in ``subway_data.json`` next to this module, so the
path is valid no matter which working directory the program is started from.
"""

from __future__ import annotations

import json
import os

DATA_FILE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "subway_data.json")


def load_subway_data(path: str = DATA_FILE_PATH) -> dict:
    """Load and minimally validate the subway dataset.

    Args:
        path: Path of the JSON file to load.

    Returns:
        The parsed JSON content as a dictionary with the keys
        ``"stations"`` and ``"connections"``.

    Raises:
        FileNotFoundError: If the file does not exist.
        ValueError: If the JSON content does not have the expected structure.
    """
    if not os.path.isfile(path):
        raise FileNotFoundError(f"Subway data file not found: {path}")

    with open(path, "r", encoding="utf-8") as handle:
        data = json.load(handle)

    if not isinstance(data, dict):
        raise ValueError("Subway data must be a JSON object")
    for key in ("stations", "connections"):
        if key not in data or not isinstance(data[key], list):
            raise ValueError(f"Subway data is missing the list '{key}'")
    return data
