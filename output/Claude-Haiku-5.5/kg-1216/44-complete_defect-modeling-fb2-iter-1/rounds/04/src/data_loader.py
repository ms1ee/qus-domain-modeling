"""Loading and saving of the Beijing Subway network dataset.

The dataset lives in ``subway_data.json`` next to this module. The file has
the structure::

    {"stations": [{"name": str, "lines": [str]}],
     "connections": [{"source": str, "dest": str, "distance": int, "line": str}]}
"""

from __future__ import annotations

import json
import os
from typing import Any

# Absolute path of the dataset file, valid regardless of the working directory.
DATA_FILE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "subway_data.json")


class DataLoadError(Exception):
    """Raised when the subway dataset cannot be read or is malformed."""


def load_subway_data(path: str = DATA_FILE_PATH) -> dict[str, Any]:
    """Load the subway dataset from a JSON file.

    Args:
        path: Path of the JSON file. Defaults to ``DATA_FILE_PATH``.

    Returns:
        The parsed JSON content as a dictionary.

    Raises:
        DataLoadError: If the file is missing, not valid JSON, or lacks the
            ``stations`` / ``connections`` lists.
    """
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except FileNotFoundError as exc:
        raise DataLoadError(f"Subway data file not found: {path}") from exc
    except json.JSONDecodeError as exc:
        raise DataLoadError(f"Subway data file is not valid JSON: {exc}") from exc
    except OSError as exc:
        raise DataLoadError(f"Cannot read subway data file: {exc}") from exc

    if not isinstance(data, dict):
        raise DataLoadError("Subway data must be a JSON object")
    if not isinstance(data.get("stations"), list):
        raise DataLoadError("Subway data must contain a 'stations' list")
    if not isinstance(data.get("connections"), list):
        raise DataLoadError("Subway data must contain a 'connections' list")
    return data


def save_subway_data(data: dict[str, Any], path: str = DATA_FILE_PATH) -> None:
    """Write the subway dataset to a JSON file.

    Args:
        data: Dataset dictionary with ``stations`` and ``connections`` keys.
        path: Destination file path.

    Raises:
        DataLoadError: If the file cannot be written.
    """
    try:
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(data, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
    except OSError as exc:
        raise DataLoadError(f"Cannot write subway data file: {exc}") from exc
