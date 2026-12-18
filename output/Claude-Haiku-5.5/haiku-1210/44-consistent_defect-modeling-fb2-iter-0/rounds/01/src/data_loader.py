"""Loading of the Beijing Subway dataset from ``subway_data.json``.

The file location is resolved relative to this module, so the loader works
from any current working directory.
"""
import json
import os

DATA_FILE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "subway_data.json")


class DataLoadError(Exception):
    """Raised when the subway dataset cannot be read or is malformed."""


def load_subway_data(path=DATA_FILE_PATH):
    """Load the subway dataset JSON file.

    Args:
        path: Path to the JSON file. Defaults to ``DATA_FILE_PATH``.

    Returns:
        dict: The JSON content of the file, with keys ``stations`` and
        ``connections``.

    Raises:
        DataLoadError: If the file is missing, not valid JSON, or not a JSON object.
    """
    if not os.path.isfile(path):
        raise DataLoadError(f"Subway data file not found: {path}")
    try:
        with open(path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
    except json.JSONDecodeError as exc:
        raise DataLoadError(f"Subway data file is not valid JSON: {exc}") from exc
    except OSError as exc:
        raise DataLoadError(f"Could not read subway data file: {exc}") from exc
    if not isinstance(data, dict):
        raise DataLoadError("Subway data file must contain a JSON object at top level")
    return data
