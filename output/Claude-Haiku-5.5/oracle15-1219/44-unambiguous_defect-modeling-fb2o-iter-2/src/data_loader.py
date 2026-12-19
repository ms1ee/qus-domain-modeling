"""
Data loading utilities for the Beijing Subway network.

The network dataset lives in ``subway_data.json`` next to this module. The
path is computed from ``__file__`` so the program works from any working
directory.
"""

import json
import os
from typing import Any, Dict

DATA_FILE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "subway_data.json")


def load_subway_data(path: str = DATA_FILE_PATH) -> Dict[str, Any]:
    """
    Load the subway dataset from a JSON file.

    Args:
        path: Path of the JSON file to read.

    Returns:
        The parsed JSON content as a dictionary with the keys
        ``"stations"`` and ``"connections"``.

    Raises:
        FileNotFoundError: If the file does not exist.
        ValueError: If the JSON content does not have the expected structure.
        json.JSONDecodeError: If the file is not valid JSON (subclass of ValueError).
    """
    if not os.path.isfile(path):
        raise FileNotFoundError(f"Subway data file not found: {path}")

    with open(path, "r", encoding="utf-8") as fh:
        data = json.load(fh)

    if not isinstance(data, dict):
        raise ValueError("Subway data must be a JSON object")

    stations = data.get("stations")
    connections = data.get("connections")
    if not isinstance(stations, list) or not isinstance(connections, list):
        raise ValueError("Subway data must contain 'stations' and 'connections' lists")

    return data


def save_subway_data(data: Dict[str, Any], path: str = DATA_FILE_PATH) -> None:
    """
    Write the subway dataset back to a JSON file.

    Args:
        data: Dataset dictionary with ``"stations"`` and ``"connections"`` keys.
        path: Destination file path.

    Raises:
        OSError: If the file cannot be written.
    """
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=2)
        fh.write("\n")
