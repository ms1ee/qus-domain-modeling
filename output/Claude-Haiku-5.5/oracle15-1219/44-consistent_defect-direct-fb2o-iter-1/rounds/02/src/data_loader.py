"""Loading of the Beijing Subway dataset from ``subway_data.json``.

The data file is located relative to this module, so the program works
from any current working directory.
"""

import json
import os

# Absolute path of src/subway_data.json, valid regardless of the working directory.
DATA_FILE_PATH = os.path.normpath(
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "subway_data.json")
)


class DataLoadError(Exception):
    """Raised when the subway dataset cannot be read or has an invalid layout."""


def load_subway_data(path=DATA_FILE_PATH):
    """Load the subway dataset from a JSON file.

    Args:
        path: Path to the JSON file. Defaults to ``DATA_FILE_PATH``.

    Returns:
        dict: The JSON content, with keys ``stations`` and ``connections``.

    Raises:
        DataLoadError: If the file is missing, unreadable, not valid JSON,
            or does not have the expected top-level structure.
    """
    if path is None:
        path = DATA_FILE_PATH
    file_path = os.path.abspath(os.fspath(path))

    try:
        with open(file_path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except FileNotFoundError as exc:
        raise DataLoadError(f"Subway data file not found: {file_path}") from exc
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
