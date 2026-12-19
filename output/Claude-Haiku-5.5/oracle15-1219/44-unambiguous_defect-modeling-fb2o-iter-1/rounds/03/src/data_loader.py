"""Data loading utilities for the Beijing Subway network.

The subway network is stored in ``subway_data.json`` located next to this
module. ``DATA_FILE_PATH`` is resolved from the module location so that the
data can be found regardless of the current working directory.
"""

import json
import os
from typing import Any, Dict

DATA_FILE_PATH: str = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "subway_data.json"
)


class DataFormatError(ValueError):
    """Raised when the subway data file does not have the expected structure."""


def load_subway_data(path: str = DATA_FILE_PATH) -> Dict[str, Any]:
    """Load and return the JSON content of the subway data file.

    Args:
        path: Location of the JSON file. Defaults to ``DATA_FILE_PATH``.

    Returns:
        The parsed JSON content as a dictionary.

    Raises:
        FileNotFoundError: If the file does not exist.
        DataFormatError: If the file is not valid JSON or not a JSON object.
    """
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except FileNotFoundError:
        raise FileNotFoundError(f"Subway data file not found: {path}") from None
    except json.JSONDecodeError as exc:
        raise DataFormatError(f"Invalid JSON in {path}: {exc}") from None

    if not isinstance(data, dict):
        raise DataFormatError(f"Subway data in {path} must be a JSON object")
    return data
