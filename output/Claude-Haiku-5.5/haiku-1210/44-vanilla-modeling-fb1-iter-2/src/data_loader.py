"""Loading of the Beijing Subway network dataset.

The dataset file ``subway_data.json`` lives next to this module, so the
location is resolved relative to this file and works from any working
directory.
"""

import json
import os

# Absolute path of src/subway_data.json, valid regardless of the current directory.
DATA_FILE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "subway_data.json")


def load_subway_data(path):
    """Load the subway dataset from a JSON file.

    Args:
        path: Path of the JSON file to read.

    Returns:
        dict: The JSON content with at least the keys ``stations`` and
        ``connections`` (missing keys are created as empty lists).

    Raises:
        OSError: If the file cannot be read.
        ValueError: If the file is not valid JSON or has an unexpected layout.
    """
    with open(path, "r", encoding="utf-8") as handle:
        try:
            data = json.load(handle)
        except json.JSONDecodeError as exc:
            raise ValueError(f"Invalid JSON in subway data file '{path}': {exc}") from exc

    if not isinstance(data, dict):
        raise ValueError("Subway data file must contain a JSON object at the top level")

    data.setdefault("stations", [])
    data.setdefault("connections", [])
    if not isinstance(data["stations"], list) or not isinstance(data["connections"], list):
        raise ValueError("'stations' and 'connections' must be JSON arrays")
    return data
