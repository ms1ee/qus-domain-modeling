"""Data loading utilities for the Beijing Subway dataset.

The dataset lives in ``subway_data.json`` next to this module. The path is
resolved relative to this file, so the program works from any working
directory.
"""

import json
import os

DATA_FILE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "subway_data.json")


def load_subway_data(path=DATA_FILE_PATH) -> dict:
    """Load and return the JSON content of the subway dataset.

    Args:
        path: Path to the JSON file. Defaults to ``DATA_FILE_PATH``.

    Returns:
        The parsed JSON content as a dictionary with the keys
        ``stations`` and ``connections``.

    Raises:
        OSError: If the file cannot be opened.
        ValueError: If the file content is not valid JSON.
    """
    with open(path, "r", encoding="utf-8") as handle:
        return json.load(handle)
