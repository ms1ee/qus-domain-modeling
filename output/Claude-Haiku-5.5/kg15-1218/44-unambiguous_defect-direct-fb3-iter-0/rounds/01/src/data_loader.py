"""Loading and saving of the Beijing Subway data file.

The data file is ``subway_data.json`` located next to this module, so the
program works regardless of the current working directory.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict

# Absolute path of src/subway_data.json, valid from any working directory.
DATA_FILE_PATH = str(Path(__file__).resolve().parent / "subway_data.json")


def load_subway_data(path: str = DATA_FILE_PATH) -> Dict[str, Any]:
    """Load the subway network JSON file and return its content as a dict.

    Args:
        path: Path of the JSON file (defaults to ``DATA_FILE_PATH``).

    Returns:
        The parsed JSON content with ``stations`` and ``connections`` lists.

    Raises:
        OSError: If the file cannot be read.
        ValueError: If the JSON is malformed or has an unexpected structure.
    """
    with open(path, "r", encoding="utf-8") as handle:
        try:
            data = json.load(handle)
        except json.JSONDecodeError as exc:
            raise ValueError(f"Invalid JSON in subway data file '{path}': {exc}") from exc

    if (
        not isinstance(data, dict)
        or not isinstance(data.get("stations"), list)
        or not isinstance(data.get("connections"), list)
    ):
        raise ValueError(
            "Subway data must be an object with 'stations' and 'connections' lists"
        )
    return data


def save_subway_data(data: Dict[str, Any], path: str = DATA_FILE_PATH) -> None:
    """Write subway network data back to a JSON file.

    Args:
        data: Dictionary with ``stations`` and ``connections`` lists.
        path: Destination file path.

    Raises:
        OSError: If the file cannot be written.
    """
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, ensure_ascii=False, indent=2)
        handle.write("\n")
