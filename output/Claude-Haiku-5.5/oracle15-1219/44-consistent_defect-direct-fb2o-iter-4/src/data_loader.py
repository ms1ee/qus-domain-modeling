"""Loading and saving of the Beijing Subway dataset stored as JSON.

The dataset file ``subway_data.json`` lives next to this module, so the
path is valid regardless of the current working directory.
"""

import json
import os

_THIS_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_FILE_PATH = os.path.join(_THIS_DIR, "subway_data.json")


class DataLoadError(Exception):
    """Raised when the subway dataset cannot be read or is malformed."""


def load_subway_data(path=DATA_FILE_PATH):
    """Load the subway dataset from a JSON file.

    Args:
        path: Path of the JSON file. Defaults to ``DATA_FILE_PATH``.

    Returns:
        dict: The JSON content, with keys ``stations`` and ``connections``.

    Raises:
        DataLoadError: If the file is missing, invalid JSON, or lacks the
            required top-level keys.
    """
    try:
        with open(path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
    except FileNotFoundError as exc:
        raise DataLoadError(f"Subway data file not found: {path}") from exc
    except json.JSONDecodeError as exc:
        raise DataLoadError(f"Subway data file is not valid JSON: {exc}") from exc
    except OSError as exc:
        raise DataLoadError(f"Cannot read subway data file: {exc}") from exc

    if not isinstance(data, dict) or "stations" not in data or "connections" not in data:
        raise DataLoadError("Subway data must contain 'stations' and 'connections' keys")
    return data


def save_subway_data(data, path=DATA_FILE_PATH):
    """Write the dataset dictionary to a JSON file.

    Args:
        data: Dictionary with ``stations`` and ``connections`` keys.
        path: Destination file path.

    Raises:
        DataLoadError: If the file cannot be written.
    """
    try:
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(data, fh, ensure_ascii=False, indent=2)
    except OSError as exc:
        raise DataLoadError(f"Cannot write subway data file: {exc}") from exc
