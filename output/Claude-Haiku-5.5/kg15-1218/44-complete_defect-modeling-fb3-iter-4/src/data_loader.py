"""Loading of the Beijing Subway network dataset.

The dataset is stored in ``subway_data.json`` next to this module. The file
is resolved relative to this module so the program works from any working
directory.
"""

import json
import os

DATA_FILE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "subway_data.json")

REQUIRED_KEYS = ("stations", "connections")


class DataLoadError(Exception):
    """Raised when the subway dataset cannot be read or is malformed."""


def load_subway_data(path=DATA_FILE_PATH):
    """Load the subway dataset from a JSON file.

    Args:
        path: Path of the JSON file. Defaults to ``DATA_FILE_PATH``.

    Returns:
        dict: The JSON content with the keys ``stations`` and ``connections``.

    Raises:
        DataLoadError: If the file is missing, not valid JSON, or lacks the
            required top-level keys.
    """
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except FileNotFoundError as exc:
        raise DataLoadError(f"subway data file not found: {path}") from exc
    except json.JSONDecodeError as exc:
        raise DataLoadError(f"subway data file is not valid JSON: {exc}") from exc
    except OSError as exc:
        raise DataLoadError(f"cannot read subway data file: {exc}") from exc

    if not isinstance(data, dict):
        raise DataLoadError("subway data must be a JSON object")
    for key in REQUIRED_KEYS:
        if key not in data or not isinstance(data[key], list):
            raise DataLoadError(f"subway data is missing list field '{key}'")
    return data
