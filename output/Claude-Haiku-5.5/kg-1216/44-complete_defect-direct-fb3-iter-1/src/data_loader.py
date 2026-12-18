"""Loading and validating the Beijing Subway data file, and building the network."""
from __future__ import annotations

import json
import os
from typing import Any, Dict

from models import SubwayNetwork

# Absolute path of src/subway_data.json, valid from any working directory.
DATA_FILE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "subway_data.json")


class DataLoadError(Exception):
    """Raised when the subway data cannot be loaded or is malformed."""


def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def validate_data_structure(data: Any) -> None:
    """Check the basic structure of the subway data dictionary.

    Raises:
        DataLoadError: if the structure does not match the expected schema.
    """
    if not isinstance(data, dict):
        raise DataLoadError("Subway data must be a JSON object")
    for key in ("stations", "connections"):
        if not isinstance(data.get(key), list):
            raise DataLoadError(f"Missing or invalid '{key}' list in subway data")

    for index, station in enumerate(data["stations"]):
        if not isinstance(station, dict) or not isinstance(station.get("name"), str):
            raise DataLoadError(f"Station entry #{index} must have a string 'name'")
        lines = station.get("lines", [])
        if not isinstance(lines, list) or not all(isinstance(x, str) for x in lines):
            raise DataLoadError(f"Station {station.get('name')!r} has an invalid 'lines' list")

    for index, conn in enumerate(data["connections"]):
        if not isinstance(conn, dict):
            raise DataLoadError(f"Connection entry #{index} must be an object")
        for key in ("source", "dest", "line"):
            if not isinstance(conn.get(key), str):
                raise DataLoadError(f"Connection entry #{index} must have a string '{key}'")
        if not _is_number(conn.get("distance")):
            raise DataLoadError(f"Connection entry #{index} must have a numeric 'distance'")


def load_subway_data(path: str = DATA_FILE_PATH) -> Dict[str, Any]:
    """Load and return the JSON content of the subway data file.

    Raises:
        DataLoadError: if the file is missing, unreadable, not valid JSON,
            or has an invalid structure.
    """
    if not os.path.isfile(path):
        raise DataLoadError(f"Subway data file not found: {path}")
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except json.JSONDecodeError as exc:
        raise DataLoadError(f"Subway data file is not valid JSON: {exc}") from exc
    except OSError as exc:
        raise DataLoadError(f"Could not read subway data file: {exc}") from exc
    validate_data_structure(data)
    return data


def save_subway_data(data: Dict[str, Any], path: str = DATA_FILE_PATH) -> None:
    """Validate and write the subway data dictionary back to a JSON file."""
    validate_data_structure(data)
    try:
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(data, handle, ensure_ascii=False, indent=2)
    except OSError as exc:
        raise DataLoadError(f"Could not write subway data file: {exc}") from exc


def build_network(data: Dict[str, Any]) -> SubwayNetwork:
    """Build a SubwayNetwork (graph model) from the loaded data dictionary.

    Raises:
        DataLoadError: if a connection refers to unknown stations or is invalid.
    """
    validate_data_structure(data)
    network = SubwayNetwork()
    for station in data["stations"]:
        network.add_station(station["name"], station.get("lines", []))
    for index, conn in enumerate(data["connections"]):
        try:
            network.add_connection(
                conn["source"], conn["dest"], conn["distance"], conn["line"]
            )
        except (ValueError, TypeError) as exc:
            raise DataLoadError(f"Connection entry #{index} is invalid: {exc}") from exc
    return network
