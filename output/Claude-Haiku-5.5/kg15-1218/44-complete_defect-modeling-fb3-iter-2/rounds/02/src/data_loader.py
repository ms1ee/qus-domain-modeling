"""Loading and saving of the Beijing Subway dataset (subway_data.json)."""

import json
import os
import tempfile

# Absolute path of src/subway_data.json, valid from any working directory.
DATA_FILE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "subway_data.json")


def load_subway_data(path):
    """Load the subway dataset from a JSON file.

    Args:
        path: Path to the JSON file.

    Returns:
        The JSON content as a dict with at least the keys
        "stations" and "connections".

    Raises:
        OSError: if the file cannot be read.
        ValueError: if the JSON is invalid or has an unexpected structure.
    """
    with open(path, "r", encoding="utf-8") as handle:
        data = json.load(handle)
    if not isinstance(data, dict):
        raise ValueError("subway data root must be a JSON object")
    data.setdefault("stations", [])
    data.setdefault("connections", [])
    return data


def save_subway_data(data, path):
    """Write the subway dataset back to a JSON file atomically.

    Args:
        data: The dataset dictionary.
        path: Destination file path.

    Raises:
        OSError: if the file cannot be written.
    """
    directory = os.path.dirname(os.path.abspath(path))
    fd, tmp_path = tempfile.mkstemp(dir=directory, suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(data, handle, ensure_ascii=False, indent=2)
        os.replace(tmp_path, path)
    except BaseException:
        if os.path.exists(tmp_path):
            os.remove(tmp_path)
        raise
