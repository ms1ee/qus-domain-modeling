"""Loading and saving of the Beijing Subway dataset (subway_data.json)."""

from __future__ import annotations

import json
import os
from typing import Any, Dict

DATA_FILE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "subway_data.json")


def _validate_structure(data: Any) -> None:
    """Check that the decoded JSON has the expected top-level structure.

    Raises:
        ValueError: If the structure does not match the documented format.
    """
    if not isinstance(data, dict):
        raise ValueError("subway data must be a JSON object")
    for key in ("stations", "connections"):
        if not isinstance(data.get(key), list):
            raise ValueError("subway data field '%s' must be a list" % key)


def load_subway_data(path: str = DATA_FILE_PATH) -> Dict[str, Any]:
    """Load the subway dataset from a JSON file.

    Args:
        path: Path of the JSON file. Defaults to ``DATA_FILE_PATH``.

    Returns:
        The decoded JSON content as a dictionary.

    Raises:
        OSError: If the file cannot be read.
        ValueError: If the file is not valid JSON or has an invalid structure.
    """
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except json.JSONDecodeError as exc:
        raise ValueError("subway data file is not valid JSON: %s" % exc) from exc
    _validate_structure(data)
    return data


def save_subway_data(data: Dict[str, Any], path: str = DATA_FILE_PATH) -> None:
    """Persist a dataset dictionary back to a JSON file.

    Args:
        data: Dataset in the ``{"stations": [...], "connections": [...]}`` format.
        path: Destination file path.

    Raises:
        ValueError: If the data structure is invalid.
        OSError: If the file cannot be written.
    """
    _validate_structure(data)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, ensure_ascii=False, indent=2)
