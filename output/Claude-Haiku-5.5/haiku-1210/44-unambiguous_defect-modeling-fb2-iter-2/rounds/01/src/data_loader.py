"""Loading of the raw Beijing Subway dataset.

The dataset lives in ``subway_data.json`` next to this module. The path is
resolved relative to this file, so the program works from any working
directory.
"""

import json
import os
from typing import Any, Dict

# Absolute path of src/subway_data.json, valid regardless of the working directory.
DATA_FILE_PATH: str = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "subway_data.json"
)


def load_subway_data(path: str = DATA_FILE_PATH) -> Dict[str, Any]:
    """Load and return the JSON content of the subway dataset.

    The returned dictionary has the form::

        {"stations": [{"name": str, "lines": [str]}],
         "connections": [{"source": str, "dest": str,
                          "distance": int, "line": str}]}

    Raises:
        OSError: if the file cannot be read.
        ValueError: if the file is not valid JSON or does not follow the schema.
    """
    with open(path, "r", encoding="utf-8") as handle:
        data = json.load(handle)

    if not isinstance(data, dict):
        raise ValueError("subway data must be a JSON object")
    for key in ("stations", "connections"):
        if key not in data:
            raise ValueError(f"subway data is missing the '{key}' section")
        if not isinstance(data[key], list):
            raise ValueError(f"subway data section '{key}' must be a list")
    return data
