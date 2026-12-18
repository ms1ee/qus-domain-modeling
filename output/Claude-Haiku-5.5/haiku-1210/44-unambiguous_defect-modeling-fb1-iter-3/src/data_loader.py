"""Loading of the Beijing Subway raw dataset from ``subway_data.json``."""

import json
import os
from typing import Any, Dict

# Absolute path of the dataset, valid no matter which directory the program is started from.
DATA_FILE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "subway_data.json")


class DataLoadError(Exception):
    """Raised when the subway dataset cannot be read or has an invalid top-level structure."""


def load_subway_data(path: str = DATA_FILE_PATH) -> Dict[str, Any]:
    """Load and return the JSON content of the subway dataset.

    Args:
        path: path of the JSON file. Defaults to ``DATA_FILE_PATH``.

    Returns:
        The parsed dictionary with the keys ``stations`` and ``connections``.

    Raises:
        DataLoadError: if the file is missing, not valid JSON, or structurally invalid.
    """
    if path is None:
        path = DATA_FILE_PATH
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except FileNotFoundError as exc:
        raise DataLoadError(f"Subway data file not found: {path}") from exc
    except json.JSONDecodeError as exc:
        raise DataLoadError(f"Subway data file is not valid JSON: {path} ({exc})") from exc
    except OSError as exc:
        raise DataLoadError(f"Cannot read subway data file: {path} ({exc})") from exc

    if not isinstance(data, dict):
        raise DataLoadError("Subway data must be a JSON object")
    for key in ("stations", "connections"):
        if key not in data or not isinstance(data[key], list):
            raise DataLoadError(f"Subway data must contain a list named '{key}'")
    return data
