"""Data loading utilities for the Beijing Subway network.

This module locates the bundled ``subway_data.json`` file regardless of the
current working directory and loads its JSON content.
"""

import json
import os
from typing import Any, Dict

# Absolute path of src/subway_data.json, valid from any working directory.
DATA_FILE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "subway_data.json")


class DataLoadError(Exception):
    """Raised when the subway data file cannot be read or parsed."""


def load_subway_data(path: str = DATA_FILE_PATH) -> Dict[str, Any]:
    """Load the subway network JSON file.

    Args:
        path: Path of the JSON file. Defaults to ``DATA_FILE_PATH``.

    Returns:
        The parsed JSON content as a dictionary.

    Raises:
        DataLoadError: If the file is missing, unreadable, not valid JSON,
            or its top-level value is not a JSON object.
    """
    try:
        with open(path, "r", encoding="utf-8") as handle:
            content = json.load(handle)
    except FileNotFoundError as exc:
        raise DataLoadError(f"Subway data file not found: {path}") from exc
    except json.JSONDecodeError as exc:
        raise DataLoadError(f"Subway data file is not valid JSON: {exc}") from exc
    except OSError as exc:
        raise DataLoadError(f"Cannot read subway data file: {exc}") from exc

    if not isinstance(content, dict):
        raise DataLoadError("Subway data file must contain a JSON object at top level")
    return content
