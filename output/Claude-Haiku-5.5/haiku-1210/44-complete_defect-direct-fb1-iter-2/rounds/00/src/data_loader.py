"""Data loading utilities for the Beijing Subway network.

The network data lives in ``subway_data.json`` next to this module. The
path is resolved relative to this file so the program works from any
working directory.
"""

import json
import os

DATA_FILE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "subway_data.json")


def load_subway_data(path=DATA_FILE_PATH):
    """Load and minimally validate the subway data file.

    Args:
        path: Path to the JSON data file.

    Returns:
        dict: The JSON content with ``stations`` and ``connections`` lists.

    Raises:
        OSError: If the file cannot be read.
        ValueError: If the JSON is malformed or lacks the expected structure.
    """
    with open(path, "r", encoding="utf-8") as fh:
        try:
            data = json.load(fh)
        except json.JSONDecodeError as exc:
            raise ValueError(f"Invalid JSON in {path}: {exc}") from exc

    if (
        not isinstance(data, dict)
        or not isinstance(data.get("stations"), list)
        or not isinstance(data.get("connections"), list)
    ):
        raise ValueError(
            "Subway data must be an object with 'stations' and 'connections' lists"
        )
    return data
