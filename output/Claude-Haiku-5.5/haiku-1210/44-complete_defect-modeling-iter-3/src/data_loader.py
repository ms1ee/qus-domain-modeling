"""Data loading utilities for the Beijing Subway fare calculation system.

The subway network dataset is stored in ``subway_data.json`` located in the
same directory as this module, so the path is valid regardless of the
current working directory.
"""

import json
import os
from typing import Any, Dict

DATA_FILE_PATH = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "subway_data.json"
)


def load_subway_data(path: str = DATA_FILE_PATH) -> Dict[str, Any]:
    """Load the subway network dataset from a JSON file.

    Args:
        path: Path of the JSON file. Defaults to ``DATA_FILE_PATH``.

    Returns:
        The parsed JSON content as a dictionary with the keys
        ``"stations"`` (list of {"name", "lines"}) and
        ``"connections"`` (list of {"source", "dest", "distance", "line"}).

    Raises:
        OSError: If the file cannot be read.
        json.JSONDecodeError: If the file is not valid JSON.
        ValueError: If the top-level structure is not as expected.
    """
    with open(path, "r", encoding="utf-8") as handle:
        data = json.load(handle)

    if not isinstance(data, dict):
        raise ValueError("Subway data must be a JSON object")
    if not isinstance(data.get("stations"), list):
        raise ValueError("Subway data must contain a 'stations' list")
    if not isinstance(data.get("connections"), list):
        raise ValueError("Subway data must contain a 'connections' list")
    return data


def save_subway_data(data: Dict[str, Any], path: str = DATA_FILE_PATH) -> str:
    """Persist the subway network dataset to a JSON file.

    Args:
        data: Dictionary in the same structure returned by ``load_subway_data``.
        path: Destination file path.

    Returns:
        The absolute path of the written file.
    """
    absolute = os.path.abspath(path)
    directory = os.path.dirname(absolute)
    if directory and not os.path.isdir(directory):
        os.makedirs(directory, exist_ok=True)
    with open(absolute, "w", encoding="utf-8") as handle:
        json.dump(data, handle, ensure_ascii=False, indent=2)
        handle.write("\n")
    return absolute
