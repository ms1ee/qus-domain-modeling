"""Loading and saving of the Beijing Subway network dataset.

The dataset is stored in ``subway_data.json`` next to this module. The path is
resolved relative to this file so the program works from any working directory.
"""

from __future__ import annotations

import json
import os
from typing import Any, Dict

# Absolute path of src/subway_data.json, valid regardless of the working directory.
DATA_FILE_PATH: str = os.path.join(os.path.dirname(os.path.abspath(__file__)), "subway_data.json")


class DataLoadError(Exception):
    """Raised when the subway dataset cannot be read or has an invalid structure."""


def load_subway_data(path: str = DATA_FILE_PATH) -> Dict[str, Any]:
    """Load the subway dataset from a JSON file.

    Args:
        path: Path of the JSON file. Defaults to ``DATA_FILE_PATH``.

    Returns:
        The JSON content of the file as a dictionary with the keys
        ``stations`` and ``connections`` (each a list).

    Raises:
        DataLoadError: If the file is missing, unreadable, not valid JSON, or
            has an invalid top-level structure.
    """
    target = os.fspath(path)
    try:
        with open(target, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except FileNotFoundError as exc:
        raise DataLoadError(f"Subway data file not found: {target}") from exc
    except json.JSONDecodeError as exc:
        raise DataLoadError(f"Subway data file is not valid JSON ({target}): {exc}") from exc
    except OSError as exc:
        raise DataLoadError(f"Cannot read subway data file ({target}): {exc}") from exc

    if not isinstance(data, dict):
        raise DataLoadError("Subway data top-level value must be a JSON object")

    for key in ("stations", "connections"):
        if key not in data:
            data[key] = []
        elif not isinstance(data[key], list):
            raise DataLoadError(f"Subway data field '{key}' must be a list")
    return data


def save_subway_data(data: Dict[str, Any], path: str = DATA_FILE_PATH) -> None:
    """Write the subway dataset back to a JSON file.

    Args:
        data: Dataset dictionary with ``stations`` and ``connections`` lists.
        path: Destination file path.

    Raises:
        DataLoadError: If the file cannot be written.
    """
    target = os.fspath(path)
    try:
        directory = os.path.dirname(os.path.abspath(target))
        os.makedirs(directory, exist_ok=True)
        with open(target, "w", encoding="utf-8") as handle:
            json.dump(data, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
    except OSError as exc:
        raise DataLoadError(f"Cannot write subway data file ({target}): {exc}") from exc
