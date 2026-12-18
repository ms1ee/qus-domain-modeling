"""Loading and saving of the Beijing Subway network data file.

The data file has the following shape:
    {"stations": [{"name": str, "lines": [str]}],
     "connections": [{"source": str, "dest": str, "distance": int, "line": str}]}
"""
import json
import os
from typing import Any, Dict

# Absolute path of src/subway_data.json, valid from any working directory.
DATA_FILE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "subway_data.json")

# Top-level keys that every data file must provide.
REQUIRED_KEYS = ("stations", "connections")


def load_subway_data(path: str = DATA_FILE_PATH) -> Dict[str, Any]:
    """Load and minimally validate the subway data file.

    Args:
        path: Path of the JSON data file.

    Returns:
        The parsed JSON content as a dictionary.

    Raises:
        FileNotFoundError: If the file does not exist.
        ValueError: If the JSON is malformed or lacks required keys.
    """
    if not os.path.isfile(path):
        raise FileNotFoundError(f"subway data file not found: {path}")
    with open(path, "r", encoding="utf-8") as fh:
        try:
            data = json.load(fh)
        except json.JSONDecodeError as exc:
            raise ValueError(f"subway data file is not valid JSON: {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError("subway data must be a JSON object")
    missing = [key for key in REQUIRED_KEYS if key not in data]
    if missing:
        raise ValueError(f"subway data is missing required keys: {', '.join(missing)}")
    return data


def save_subway_data(data: Dict[str, Any], path: str = DATA_FILE_PATH) -> None:
    """Persist the (possibly updated) subway data back to a JSON file.

    Args:
        data: The data dictionary to write.
        path: Destination JSON file path.
    """
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=2)
        fh.write("\n")
