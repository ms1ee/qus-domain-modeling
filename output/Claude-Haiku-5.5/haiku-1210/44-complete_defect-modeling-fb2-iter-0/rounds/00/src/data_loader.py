"""Loading of the Beijing Subway network dataset.

The dataset lives in ``src/subway_data.json`` and is located relative to this
module, so the program works from any working directory.
"""

import json
import os

DATA_FILE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "subway_data.json")


def load_subway_data(path=None) -> dict:
    """Load the subway network JSON file and return its parsed content.

    Args:
        path: Optional path of the JSON file. Defaults to ``DATA_FILE_PATH``.

    Returns:
        The parsed JSON content as a dictionary with the keys
        ``"stations"`` and ``"connections"``.

    Raises:
        OSError: If the file cannot be read.
        ValueError: If the JSON content does not have the expected structure.
        json.JSONDecodeError: If the file is not valid JSON (subclass of ValueError).
    """
    file_path = DATA_FILE_PATH if path is None else path
    with open(file_path, "r", encoding="utf-8") as handle:
        data = json.load(handle)

    if not isinstance(data, dict):
        raise ValueError("subway data must be a JSON object")
    for key in ("stations", "connections"):
        if key not in data or not isinstance(data[key], list):
            raise ValueError(f"subway data is missing the '{key}' list")
    return data
