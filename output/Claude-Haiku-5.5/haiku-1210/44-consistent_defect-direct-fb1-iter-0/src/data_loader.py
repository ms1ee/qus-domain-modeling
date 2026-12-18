"""Data loading utilities for the Beijing Subway network.

The network dataset lives in ``subway_data.json`` next to this module. The
file contains station records and directed connection records.
"""

import json
import os
from typing import Any, Dict

DATA_FILE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "subway_data.json")


class DataLoadError(ValueError):
    """Raised when the subway dataset has an invalid structure."""


def load_subway_data(path: str = DATA_FILE_PATH) -> Dict[str, Any]:
    """Load and minimally validate the subway dataset.

    Args:
        path: Path to the JSON data file. Defaults to ``DATA_FILE_PATH``,
            which is valid from any working directory.

    Returns:
        The parsed JSON content as a dictionary with ``stations`` and
        ``connections`` lists.

    Raises:
        FileNotFoundError: If the file does not exist.
        json.JSONDecodeError: If the file content is not valid JSON.
        OSError: If the file cannot be read for another reason.
        DataLoadError: If the content does not have the expected structure.
    """
    with open(path, "r", encoding="utf-8") as fh:
        data = json.load(fh)

    if not isinstance(data, dict):
        raise DataLoadError("subway data root must be a JSON object")
    for key in ("stations", "connections"):
        if key not in data or not isinstance(data[key], list):
            raise DataLoadError(f"subway data must contain a list named '{key}'")
    return data
