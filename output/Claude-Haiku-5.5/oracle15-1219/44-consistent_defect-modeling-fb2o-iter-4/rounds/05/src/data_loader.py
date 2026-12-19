"""Loading of the Beijing Subway dataset from ``subway_data.json``.

The data file is located relative to this module, so the program works from
any current working directory.
"""

import json
import os
from typing import Any, Dict

DATA_FILE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "subway_data.json")

REQUIRED_KEYS = ("stations", "connections")


def load_subway_data(path: str = DATA_FILE_PATH) -> Dict[str, Any]:
    """Load and minimally validate the subway dataset.

    Args:
        path: Path of the JSON data file.

    Returns:
        The JSON content as a dictionary with ``stations`` and ``connections`` lists.

    Raises:
        OSError: If the file cannot be read.
        ValueError: If the JSON is malformed or lacks the required structure.
    """
    with open(path, "r", encoding="utf-8") as handle:
        data = json.load(handle)

    if not isinstance(data, dict):
        raise ValueError("subway data must be a JSON object")
    for key in REQUIRED_KEYS:
        if key not in data or not isinstance(data[key], list):
            raise ValueError(f"subway data must contain a list named '{key}'")
    return data


def save_subway_data(data: Dict[str, Any], path: str = DATA_FILE_PATH) -> None:
    """Write the dataset back to a JSON file (UTF-8, pretty-printed).

    Args:
        data: The dataset dictionary.
        path: Destination file path.

    Raises:
        OSError: If the file cannot be written.
    """
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, ensure_ascii=False, indent=2)
        handle.write("\n")
