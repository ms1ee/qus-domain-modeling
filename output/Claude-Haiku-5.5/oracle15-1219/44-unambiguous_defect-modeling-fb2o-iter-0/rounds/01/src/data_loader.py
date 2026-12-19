"""Loading of the Beijing Subway network dataset from the JSON data file.

The data file ``subway_data.json`` lives next to this module, so the
location is resolved relative to this file and works from any working
directory.
"""

import json
import os

DATA_FILE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "subway_data.json")


class DataLoadError(Exception):
    """Raised when the subway data file cannot be read or has an invalid structure."""


def load_subway_data(path=DATA_FILE_PATH):
    """Load and minimally validate the subway dataset.

    Args:
        path: Path to the JSON data file.

    Returns:
        dict: The JSON content, always containing list values for the keys
        ``"stations"`` and ``"connections"``.

    Raises:
        DataLoadError: If the file is missing, unreadable, not valid JSON,
            or does not have the expected top-level structure.
    """
    if path is None:
        path = DATA_FILE_PATH
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except FileNotFoundError:
        raise DataLoadError(f"Subway data file not found: {path}") from None
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise DataLoadError(f"Subway data file is not valid JSON ({path}): {exc}") from exc
    except OSError as exc:
        raise DataLoadError(f"Cannot read subway data file {path}: {exc}") from exc

    if not isinstance(data, dict):
        raise DataLoadError("Subway data file must contain a JSON object at the top level")
    for key in ("stations", "connections"):
        if not isinstance(data.get(key), list):
            raise DataLoadError(f"Subway data field '{key}' must be a list")
    return data
