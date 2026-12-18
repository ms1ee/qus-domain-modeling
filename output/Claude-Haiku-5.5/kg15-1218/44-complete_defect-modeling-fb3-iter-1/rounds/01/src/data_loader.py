"""Data loading utilities for the Beijing Subway network dataset.

The dataset lives in ``subway_data.json`` next to this module, so it can be
located from any working directory.
"""

from __future__ import annotations

import json
import os
from typing import Any, Dict, Optional

# Absolute path of src/subway_data.json, valid regardless of the working directory.
DATA_FILE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "subway_data.json")


def load_subway_data(path: Optional[str] = None) -> Dict[str, Any]:
    """Load the subway dataset from a JSON file.

    Args:
        path: Optional path to the JSON file. Defaults to ``DATA_FILE_PATH``.

    Returns:
        The parsed JSON content as a dictionary with the keys
        ``stations`` and ``connections``.

    Raises:
        OSError: If the file cannot be opened.
        ValueError: If the JSON is malformed or has an unexpected top-level type.
    """
    file_path = path or DATA_FILE_PATH
    with open(file_path, "r", encoding="utf-8") as fh:
        data = json.load(fh)
    if not isinstance(data, dict):
        raise ValueError("Subway data file must contain a JSON object at the top level")
    return data
