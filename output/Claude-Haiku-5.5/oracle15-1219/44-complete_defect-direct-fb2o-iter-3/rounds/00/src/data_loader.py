"""Loading and saving of the Beijing Subway data file.

The data file is located relative to this module, so the program works
regardless of the current working directory.
"""

import json
import os

DATA_FILE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "subway_data.json")


def load_subway_data(path=DATA_FILE_PATH):
    """Load the subway network JSON file and return its content as a dict.

    Raises:
        FileNotFoundError: if the file does not exist.
        ValueError: if the file is not valid JSON or lacks the required keys.
    """
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except FileNotFoundError:
        raise FileNotFoundError(f"Subway data file not found: {path}") from None
    except json.JSONDecodeError as exc:
        raise ValueError(f"Subway data file is not valid JSON: {exc}") from exc

    if not isinstance(data, dict) or "stations" not in data or "connections" not in data:
        raise ValueError("Subway data file must contain 'stations' and 'connections' keys")
    return data


def save_subway_data(data, path=DATA_FILE_PATH):
    """Write the subway network dict back to a JSON file (UTF-8, indented)."""
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, ensure_ascii=False, indent=2)
        handle.write("\n")
