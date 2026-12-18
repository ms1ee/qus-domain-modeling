"""Loading of the Beijing Subway network dataset.

The dataset lives in ``subway_data.json`` next to this module, so the
loader works regardless of the current working directory.
"""

from __future__ import annotations

import json
import os

# Absolute path of src/subway_data.json, valid from any working directory.
DATA_FILE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "subway_data.json")


def load_subway_data(path: str = DATA_FILE_PATH) -> dict:
    """Load and return the JSON content of the subway dataset file.

    Args:
        path: Path to the JSON file (defaults to DATA_FILE_PATH).

    Returns:
        The parsed JSON content as a dictionary with keys
        ``stations`` and ``connections``.

    Raises:
        OSError: If the file cannot be read.
        json.JSONDecodeError: If the file is not valid JSON.
        ValueError: If the top-level JSON value is not an object.
    """
    with open(path, "r", encoding="utf-8") as handle:
        data = json.load(handle)
    if not isinstance(data, dict):
        raise ValueError(f"Subway data file '{path}' must contain a JSON object")
    return data
