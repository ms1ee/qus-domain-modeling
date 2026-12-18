"""Loads the Beijing Subway network dataset from the JSON data file.

The dataset file lives next to this module (``src/subway_data.json``), so
``DATA_FILE_PATH`` is resolved from this module's location and is valid no
matter which directory the program is started from.
"""

import json
import os
from typing import Any, Dict

from models import DataError

DATA_FILE_PATH: str = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "subway_data.json"
)


def load_subway_data(path: str = DATA_FILE_PATH) -> Dict[str, Any]:
    """Read the subway dataset JSON file and return its content as a dict.

    Args:
        path: Location of the JSON file. Defaults to ``DATA_FILE_PATH``.

    Returns:
        The parsed JSON object with the keys ``stations`` and ``connections``.

    Raises:
        DataError: If the file is missing, is not valid JSON, or does not
            have the expected top-level structure.
    """
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except FileNotFoundError as exc:
        raise DataError(f"Subway data file not found: {path}") from exc
    except json.JSONDecodeError as exc:
        raise DataError(f"Subway data file is not valid JSON: {exc}") from exc
    except OSError as exc:
        raise DataError(f"Cannot read subway data file: {exc}") from exc

    if not isinstance(data, dict):
        raise DataError("Subway data must be a JSON object")
    if not isinstance(data.get("stations"), list):
        raise DataError("Subway data must contain a 'stations' list")
    if not isinstance(data.get("connections"), list):
        raise DataError("Subway data must contain a 'connections' list")
    return data
