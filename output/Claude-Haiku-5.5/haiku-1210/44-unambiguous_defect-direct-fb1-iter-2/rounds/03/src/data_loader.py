"""Loading of the Beijing Subway network dataset (subway_data.json).

The data file lives next to this module, so the loader works regardless of the
current working directory.
"""

import json
import os
from typing import Any, Dict

DATA_FILE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "subway_data.json")


class DataLoadError(ValueError):
    """Raised when the subway dataset file exists but cannot be parsed."""


def load_subway_data(path: str = DATA_FILE_PATH) -> Dict[str, Any]:
    """Load the subway dataset and return its JSON content as a dictionary.

    Args:
        path: Path of the JSON data file. Defaults to ``DATA_FILE_PATH``.

    Returns:
        The JSON content of the file (normally a dict with the keys
        ``"stations"`` and ``"connections"``).

    Raises:
        FileNotFoundError: If the file does not exist.
        DataLoadError: If the file is not valid JSON or cannot be read.
    """
    path = os.fspath(path)
    try:
        with open(path, "r", encoding="utf-8") as handle:
            return json.load(handle)
    except FileNotFoundError:
        raise
    except json.JSONDecodeError as exc:
        raise DataLoadError(f"Subway data file is not valid JSON: {path} ({exc})") from exc
    except OSError as exc:
        raise DataLoadError(f"Cannot read subway data file: {path} ({exc})") from exc
