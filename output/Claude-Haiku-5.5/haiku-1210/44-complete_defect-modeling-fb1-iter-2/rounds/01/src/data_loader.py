"""Data loading utilities for the Beijing Subway network dataset.

The dataset lives in ``subway_data.json`` next to this module, so
``DATA_FILE_PATH`` is valid regardless of the current working directory.
"""

import json
import os
from typing import Any, Dict

_MODULE_DIR = os.path.dirname(os.path.abspath(__file__))

#: Absolute path of the subway dataset file (src/subway_data.json).
DATA_FILE_PATH = os.path.join(_MODULE_DIR, "subway_data.json")


class DataLoadError(Exception):
    """Raised when the subway dataset cannot be read or has a malformed structure."""


def load_subway_data(path: str = DATA_FILE_PATH) -> Dict[str, Any]:
    """Load and minimally validate the subway dataset.

    Args:
        path: Path of the JSON file. Defaults to ``DATA_FILE_PATH``.

    Returns:
        The parsed JSON content as a dictionary with ``stations`` and
        ``connections`` lists.

    Raises:
        DataLoadError: If the file is missing, unreadable, not valid JSON,
            or does not have the expected structure.
    """
    if path is None:
        path = DATA_FILE_PATH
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
    for key in ("stations", "connections"):
        if not isinstance(data.get(key), list):
            raise DataLoadError(f"Subway data must contain a list named '{key}'")
    return data
