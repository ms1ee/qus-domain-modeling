"""Data loading utilities for the Beijing Subway network.

The network dataset lives in ``subway_data.json`` next to this module. The
path is resolved relative to this file so the program works from any working
directory.
"""

from __future__ import annotations

import json
import os
from typing import Any, Dict

DATA_FILE_PATH: str = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "subway_data.json"
)

REQUIRED_TOP_LEVEL_KEYS = ("stations", "connections")


def load_subway_data(path: str = DATA_FILE_PATH) -> Dict[str, Any]:
    """Load and return the subway dataset from a JSON file.

    Args:
        path: Path of the JSON file. Defaults to ``DATA_FILE_PATH``.

    Returns:
        The parsed JSON content as a dictionary with at least the keys
        ``stations`` and ``connections``.

    Raises:
        OSError: If the file cannot be read.
        ValueError: If the JSON is malformed or lacks required keys.
    """
    with open(path, "r", encoding="utf-8") as handle:
        data = json.load(handle)

    if not isinstance(data, dict):
        raise ValueError("Subway data must be a JSON object")

    missing = [key for key in REQUIRED_TOP_LEVEL_KEYS if key not in data]
    if missing:
        raise ValueError(f"Subway data is missing keys: {', '.join(missing)}")

    return data
