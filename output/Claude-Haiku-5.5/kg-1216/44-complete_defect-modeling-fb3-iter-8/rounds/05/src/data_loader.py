"""Loading of the Beijing Subway raw dataset.

The dataset lives in ``src/subway_data.json`` and has the structure::

    {"stations":    [{"name": str, "lines": [str]}],
     "connections": [{"source": str, "dest": str, "distance": int, "line": str}]}

``DATA_FILE_PATH`` is resolved relative to this module, so the data can be
loaded from any working directory.
"""

import json
import os
from typing import Any, Dict

try:
    from .errors import DataLoadError
except ImportError:  # imported as a top-level module (src/ on sys.path)
    from errors import DataLoadError

_MODULE_DIR = os.path.dirname(os.path.abspath(__file__))

#: Absolute path of ``src/subway_data.json``, valid from any working directory.
DATA_FILE_PATH = os.path.join(_MODULE_DIR, "subway_data.json")

_REQUIRED_KEYS = ("stations", "connections")


def load_subway_data(path: str = DATA_FILE_PATH) -> Dict[str, Any]:
    """Load and minimally validate the subway dataset.

    Args:
        path: Path of the JSON data file.

    Returns:
        The parsed JSON content as a dictionary.

    Raises:
        DataLoadError: If the file is missing, cannot be read, is not valid
            JSON, or does not contain the required top-level lists.
    """
    if not os.path.isfile(path):
        raise DataLoadError(f"Subway data file not found: {path}")

    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except json.JSONDecodeError as exc:
        raise DataLoadError(f"Subway data file is not valid JSON: {exc}") from exc
    except OSError as exc:
        raise DataLoadError(f"Cannot read subway data file: {exc}") from exc

    if not isinstance(data, dict):
        raise DataLoadError("Subway data root must be a JSON object")

    for key in _REQUIRED_KEYS:
        if not isinstance(data.get(key), list):
            raise DataLoadError(f"Subway data is missing the list '{key}'")

    return data
