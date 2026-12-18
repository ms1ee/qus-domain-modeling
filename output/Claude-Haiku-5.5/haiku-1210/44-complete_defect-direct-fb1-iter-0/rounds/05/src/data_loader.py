"""
Data loading utilities for the Beijing Subway network.

The network dataset lives in ``subway_data.json`` next to this module. The
path is resolved relative to this file so that the program works from any
current working directory.
"""

import json
import os

DATA_FILE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "subway_data.json")


def load_subway_data(path=DATA_FILE_PATH):
    """Load the subway dataset and return its JSON content.

    Args:
        path: path of the JSON file (defaults to ``DATA_FILE_PATH``).

    Returns:
        dict: the JSON content, normally with keys ``stations`` and
        ``connections``.

    Raises:
        OSError: if the file cannot be read.
        ValueError: if the file does not contain valid JSON.
    """
    with open(path, "r", encoding="utf-8") as handle:
        try:
            return json.load(handle)
        except json.JSONDecodeError as exc:
            raise ValueError(f"invalid JSON in {path}: {exc}") from exc


def save_subway_data(data, path=DATA_FILE_PATH):
    """Persist the dataset back to a JSON file.

    Args:
        data: dataset dictionary with ``stations`` and ``connections``.
        path: destination file path.

    Raises:
        OSError: if the file cannot be written.
        ValueError: if ``data`` is not a dictionary.
    """
    if not isinstance(data, dict):
        raise ValueError("subway data must be a dictionary")
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, ensure_ascii=False, indent=2)
        handle.write("\n")
