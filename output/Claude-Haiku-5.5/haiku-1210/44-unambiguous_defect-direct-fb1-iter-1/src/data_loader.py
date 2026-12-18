"""
Data loading utilities for the Beijing Subway network.

The network data lives in ``subway_data.json`` located next to this module.
``DATA_FILE_PATH`` is resolved from the location of this file, so it is valid
regardless of the current working directory.
"""

import json
import os
import tempfile

DATA_FILE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "subway_data.json")


class SubwayDataError(Exception):
    """Raised when the subway data file is missing, unreadable or malformed."""


def load_subway_data(path=DATA_FILE_PATH):
    """
    Load the subway network JSON file.

    Args:
        path: Path to the JSON file. Defaults to ``DATA_FILE_PATH``.

    Returns:
        dict: The parsed JSON content with the keys ``stations`` and ``connections``.

    Raises:
        SubwayDataError: If the file cannot be read, is not valid JSON, or lacks
            the required structure.
    """
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except FileNotFoundError as exc:
        raise SubwayDataError(f"subway data file not found: {path}") from exc
    except json.JSONDecodeError as exc:
        raise SubwayDataError(f"subway data file is not valid JSON: {exc}") from exc
    except OSError as exc:
        raise SubwayDataError(f"cannot read subway data file: {exc}") from exc

    if not isinstance(data, dict):
        raise SubwayDataError("subway data must be a JSON object")
    if not isinstance(data.get("stations"), list):
        raise SubwayDataError("subway data must contain a 'stations' list")
    if not isinstance(data.get("connections"), list):
        raise SubwayDataError("subway data must contain a 'connections' list")
    return data


def save_subway_data(data, path=DATA_FILE_PATH):
    """
    Write the subway network data to a JSON file atomically.

    Args:
        data: Dictionary with ``stations`` and ``connections`` keys.
        path: Destination file path.

    Raises:
        SubwayDataError: If the file cannot be written.
    """
    directory = os.path.dirname(os.path.abspath(path))
    try:
        fd, temp_path = tempfile.mkstemp(dir=directory, suffix=".tmp")
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(data, handle, ensure_ascii=False, indent=2)
        os.replace(temp_path, path)
    except OSError as exc:
        raise SubwayDataError(f"cannot write subway data file: {exc}") from exc
