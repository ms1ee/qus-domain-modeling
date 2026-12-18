"""Loading and saving of the Beijing Subway dataset (subway_data.json).

The dataset has the form::

    {"stations": [{"name": str, "lines": [str]}],
     "connections": [{"source": str, "dest": str, "distance": int, "line": str}]}

Distances are expressed in meters.
"""

from __future__ import annotations

import json
import os
from typing import Any, Dict

# Absolute path of subway_data.json, valid regardless of the working directory.
DATA_FILE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "subway_data.json")


def _validate_structure(data: Any, path: str) -> None:
    """Check that the loaded dataset has the expected top-level structure.

    Raises:
        ValueError: If the structure is not a dictionary with list fields.
    """
    if not isinstance(data, dict):
        raise ValueError(f"'{path}' must contain a JSON object at the top level")
    for key in ("stations", "connections"):
        if not isinstance(data.get(key), list):
            raise ValueError(f"'{path}' must contain a list under the key '{key}'")


def load_subway_data(path: str = DATA_FILE_PATH) -> Dict[str, Any]:
    """Load the subway dataset from a JSON file.

    Args:
        path: Path of the JSON file. Defaults to ``DATA_FILE_PATH``.

    Returns:
        The JSON content of the file as a dictionary.

    Raises:
        OSError: If the file cannot be read.
        ValueError: If the file is not valid JSON or has a wrong structure.
    """
    with open(path, "r", encoding="utf-8") as fh:
        try:
            data = json.load(fh)
        except json.JSONDecodeError as exc:
            raise ValueError(f"Invalid JSON in '{path}': {exc}") from exc
    _validate_structure(data, path)
    return data


def save_subway_data(data: Dict[str, Any], path: str = DATA_FILE_PATH) -> None:
    """Persist the subway dataset to a JSON file.

    Args:
        data: Dataset dictionary with ``stations`` and ``connections`` lists.
        path: Destination file path.

    Raises:
        ValueError: If the dataset structure is invalid.
        OSError: If the file cannot be written.
    """
    _validate_structure(data, path)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=2)
        fh.write("\n")
