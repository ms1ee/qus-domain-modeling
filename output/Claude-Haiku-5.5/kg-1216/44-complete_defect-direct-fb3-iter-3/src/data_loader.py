"""Loading of the Beijing Subway network dataset (subway_data.json)."""

import json
import os

# Absolute path of src/subway_data.json, valid regardless of the working directory.
DATA_FILE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "subway_data.json")


def load_subway_data(path=DATA_FILE_PATH) -> dict:
    """Load the subway dataset and return its JSON content as a dict.

    Args:
        path: Location of the JSON file. Defaults to ``DATA_FILE_PATH``.

    Returns:
        The parsed dictionary with the keys ``stations`` and ``connections``.

    Raises:
        FileNotFoundError: If the file does not exist.
        ValueError: If the file is not valid JSON or does not have the
            expected structure.
    """
    if path is None:
        path = DATA_FILE_PATH

    try:
        with open(path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
    except FileNotFoundError as exc:
        raise FileNotFoundError(f"Subway data file not found: {path}") from exc
    except json.JSONDecodeError as exc:
        raise ValueError(f"Subway data file is not valid JSON: {path} ({exc})") from exc

    if not isinstance(data, dict):
        raise ValueError("Subway data must be a JSON object")
    for key in ("stations", "connections"):
        if not isinstance(data.get(key, []), list):
            raise ValueError(f"Subway data field '{key}' must be a list")
    return data
