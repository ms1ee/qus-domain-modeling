"""Loading of the Beijing Subway dataset stored in ``subway_data.json``."""

import json
import os

# Absolute path of the dataset, valid no matter which directory the program is started from.
DATA_FILE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "subway_data.json")

# Top-level keys that must be present in the dataset.
REQUIRED_KEYS = ("stations", "connections")


class DataLoadError(Exception):
    """Raised when the subway dataset cannot be read or has an invalid top-level structure."""


def load_subway_data(path=DATA_FILE_PATH):
    """Read the subway dataset from a JSON file and return its content as a dictionary.

    Args:
        path: Path of the JSON file. Defaults to ``DATA_FILE_PATH``.

    Returns:
        dict: The parsed JSON content with ``stations`` and ``connections`` keys.

    Raises:
        DataLoadError: If the file is missing, unreadable, not valid JSON, or incomplete.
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
        raise DataLoadError("Subway data file must contain a JSON object at the top level")

    missing = [key for key in REQUIRED_KEYS if key not in data]
    if missing:
        raise DataLoadError(f"Subway data file is missing required key(s): {', '.join(missing)}")
    return data
