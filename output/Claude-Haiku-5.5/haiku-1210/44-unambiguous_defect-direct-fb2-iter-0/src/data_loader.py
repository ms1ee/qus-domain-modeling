"""
Data loading utilities for the Beijing Subway fare calculation system.

The subway network dataset lives in ``subway_data.json`` next to this module.
``DATA_FILE_PATH`` is resolved relative to this file so that the data can be
loaded correctly from any working directory.
"""

import json
import os

_MODULE_DIR = os.path.dirname(os.path.abspath(__file__))

# Absolute path of src/subway_data.json, valid from any working directory.
DATA_FILE_PATH = os.path.join(_MODULE_DIR, "subway_data.json")


def load_subway_data(path=DATA_FILE_PATH):
    """Load the subway network dataset.

    Args:
        path: Path to the JSON data file. Defaults to ``DATA_FILE_PATH``.

    Returns:
        dict: The parsed JSON content, with the keys ``stations`` and
        ``connections``.

    Raises:
        OSError: If the file cannot be read.
        ValueError: If the file is not valid JSON or its top-level value is
            not a JSON object.
    """
    with open(path, "r", encoding="utf-8") as handle:
        data = json.load(handle)
    if not isinstance(data, dict):
        raise ValueError("subway data file must contain a JSON object")
    return data
