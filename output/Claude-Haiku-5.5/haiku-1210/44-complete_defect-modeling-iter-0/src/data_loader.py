"""Load and save the Beijing Subway network dataset stored in JSON form.

The dataset file lives next to this module as ``subway_data.json``. The
module-level constant ``DATA_FILE_PATH`` is resolved from this file's location,
so it is valid regardless of the current working directory.
"""

import json
import os

DATA_FILE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "subway_data.json")


def load_subway_data(path):
    """Load the subway dataset from a JSON file.

    Args:
        path: Path of the JSON file to read.

    Returns:
        dict: The JSON content, containing the keys ``stations`` and
        ``connections``.

    Raises:
        OSError: If the file cannot be read.
        ValueError: If the JSON is malformed or does not follow the expected
            structure.
    """
    with open(path, "r", encoding="utf-8") as fh:
        data = json.load(fh)
    _validate_structure(data, path)
    return data


def save_subway_data(data, path):
    """Write the subway dataset to a JSON file.

    Args:
        data: Dataset dictionary with ``stations`` and ``connections`` keys.
        path: Destination file path. Parent directories are created if needed.

    Raises:
        OSError: If the file cannot be written.
    """
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=2)


def _validate_structure(data, path):
    """Check the top-level structure of a loaded dataset.

    Args:
        data: Object produced by ``json.load``.
        path: Source path, used in error messages.

    Raises:
        ValueError: If the structure is invalid.
    """
    if not isinstance(data, dict):
        raise ValueError(f"Subway data file '{path}' must contain a JSON object")
    for key in ("stations", "connections"):
        if key not in data or not isinstance(data[key], list):
            raise ValueError(f"Subway data file '{path}' must contain a list under '{key}'")
