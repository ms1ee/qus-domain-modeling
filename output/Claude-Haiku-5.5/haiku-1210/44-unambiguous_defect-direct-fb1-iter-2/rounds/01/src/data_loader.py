"""Loading of the Beijing Subway network dataset (subway_data.json).

The data file lives next to this module, so the loader works regardless of the
current working directory.
"""

import json
import os
from typing import Any, Dict

DATA_FILE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "subway_data.json")


class DataLoadError(ValueError):
    """Raised when the subway dataset cannot be read or has an invalid structure."""


def load_subway_data(path: str = DATA_FILE_PATH) -> Dict[str, Any]:
    """Load the subway dataset and return its JSON content as a dictionary.

    Args:
        path: Path of the JSON data file. Defaults to ``DATA_FILE_PATH``.

    Returns:
        A dict with the keys ``"stations"`` and ``"connections"``.

    Raises:
        DataLoadError: If the file is missing, is not valid JSON, or has an
            unexpected structure.
    """
    path = os.fspath(path)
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
        if not isinstance(data.get(key), list):
            raise DataLoadError(f"Subway data must contain a list under '{key}'")
    return data
