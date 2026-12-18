"""Loading and saving of the Beijing Subway dataset (subway_data.json).

The dataset file lives next to this module, so the loader works regardless of
the current working directory.
"""
from __future__ import annotations

import json
import os
from typing import Any

# Absolute path of src/subway_data.json, valid from any working directory.
DATA_FILE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "subway_data.json")


class DataLoadError(Exception):
    """Raised when the subway dataset cannot be read or has an invalid structure."""


def load_subway_data(path: str = DATA_FILE_PATH) -> dict[str, Any]:
    """Load the subway dataset and return its JSON content as a dictionary.

    Args:
        path: Path of the JSON file to read.

    Returns:
        The parsed dictionary with the keys "stations" and "connections".

    Raises:
        DataLoadError: If the file is missing, malformed or structurally invalid.
    """
    try:
        with open(path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
    except FileNotFoundError as exc:
        raise DataLoadError(f"subway data file not found: {path}") from exc
    except json.JSONDecodeError as exc:
        raise DataLoadError(f"subway data file is not valid JSON: {exc}") from exc
    except OSError as exc:
        raise DataLoadError(f"cannot read subway data file: {exc}") from exc

    if (
        not isinstance(data, dict)
        or not isinstance(data.get("stations"), list)
        or not isinstance(data.get("connections"), list)
    ):
        raise DataLoadError(
            "subway data must be an object with 'stations' and 'connections' lists"
        )
    return data


def save_subway_data(data: dict[str, Any], path: str = DATA_FILE_PATH) -> None:
    """Write the dataset dictionary back to a JSON file.

    Args:
        data: Dataset dictionary in the same structure as the input file.
        path: Destination file path.

    Raises:
        DataLoadError: If the file cannot be written.
    """
    try:
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(data, fh, ensure_ascii=False, indent=2)
            fh.write("\n")
    except OSError as exc:
        raise DataLoadError(f"cannot write subway data file: {exc}") from exc
