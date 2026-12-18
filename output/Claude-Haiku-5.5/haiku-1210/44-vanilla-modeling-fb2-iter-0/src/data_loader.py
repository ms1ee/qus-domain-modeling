"""Loading of the Beijing Subway network dataset from ``subway_data.json``."""

import json
import os
from typing import Any, Dict

DATA_FILE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "subway_data.json")


def load_subway_data(path: str = DATA_FILE_PATH) -> Dict[str, Any]:
    """Read the subway dataset file and return its JSON content as a dict.

    The file must contain a JSON object with a ``stations`` list and a
    ``connections`` list.

    Args:
        path: Path of the JSON data file. Defaults to ``DATA_FILE_PATH``.

    Returns:
        The parsed JSON content.

    Raises:
        OSError: If the file cannot be read.
        ValueError: If the JSON is malformed or does not have the expected structure.
    """
    with open(path, "r", encoding="utf-8") as handle:
        data = json.load(handle)

    if not isinstance(data, dict):
        raise ValueError("subway data must be a JSON object")
    for key in ("stations", "connections"):
        if key not in data or not isinstance(data[key], list):
            raise ValueError(f"subway data must contain a list named '{key}'")
    return data
