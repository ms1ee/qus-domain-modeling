"""Loading of the Beijing Subway dataset from ``subway_data.json``.

The data file lives next to this module, so ``DATA_FILE_PATH`` is valid
regardless of the working directory from which the program is started.
"""

import json
import os

DATA_FILE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "subway_data.json")


class DataLoadError(Exception):
    """Raised when the subway dataset cannot be read or has an invalid structure."""


def load_subway_data(path=DATA_FILE_PATH) -> dict:
    """Load and return the JSON content of the subway dataset file.

    Args:
        path: Path to the JSON file. Defaults to ``DATA_FILE_PATH``.

    Returns:
        The parsed dictionary with the ``stations`` and ``connections`` lists.

    Raises:
        DataLoadError: If the file is missing, unreadable, not valid JSON,
            or does not contain the required top-level lists.
    """
    path = os.fspath(path)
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
        raise DataLoadError("Subway data must be a JSON object")
    for key in ("stations", "connections"):
        if not isinstance(data.get(key), list):
            raise DataLoadError(f"Subway data is missing the list '{key}'")
    return data
