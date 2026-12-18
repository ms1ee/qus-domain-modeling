"""Loading of the Beijing Subway dataset from ``subway_data.json``.

The JSON file has the structure::

    {"stations": [{"name": str, "lines": [str]}],
     "connections": [{"source": str, "dest": str, "distance": int, "line": str}]}

Distances are in meters.
"""

import json
import os

from models import SubwayNetwork

# Absolute path of the dataset, valid regardless of the current working directory.
DATA_FILE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "subway_data.json")


class DataLoadError(Exception):
    """Raised when the subway dataset cannot be read or has an invalid structure."""


def load_subway_data(path=DATA_FILE_PATH):
    """Read the subway dataset file and return its JSON content as a dict.

    Args:
        path: path of the JSON file.

    Returns:
        dict with the keys "stations" and "connections".

    Raises:
        DataLoadError: if the file is missing, not valid JSON or malformed.
    """
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except FileNotFoundError as exc:
        raise DataLoadError(f"Subway data file not found: {path}") from exc
    except json.JSONDecodeError as exc:
        raise DataLoadError(f"Subway data file is not valid JSON: {exc}") from exc
    except OSError as exc:
        raise DataLoadError(f"Cannot read subway data file: {exc}") from exc

    if not isinstance(data, dict):
        raise DataLoadError("Subway data must be a JSON object")
    if not isinstance(data.get("stations", []), list):
        raise DataLoadError("'stations' must be a list")
    if not isinstance(data.get("connections", []), list):
        raise DataLoadError("'connections' must be a list")
    return data


def _as_distance(value):
    """Convert a raw distance value to a number, or return None if impossible."""
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return value
    try:
        return float(str(value).strip())
    except ValueError:
        return None


def build_network(data):
    """Build a SubwayNetwork (graph + station mapping) from the raw dataset.

    Stations listed only in connections are added automatically. Connections
    that are malformed or self-loops are skipped; they are reported by the
    data integrity check instead.

    Args:
        data: dict as returned by load_subway_data().

    Returns:
        SubwayNetwork instance.
    """
    network = SubwayNetwork()

    for entry in data.get("stations", []):
        if not isinstance(entry, dict):
            continue
        name = str(entry.get("name", "")).strip()
        if not name:
            continue
        lines = [str(line).strip() for line in entry.get("lines", []) or []]
        network.add_station(name, lines)

    for conn in data.get("connections", []):
        if not isinstance(conn, dict):
            continue
        source = str(conn.get("source", "")).strip()
        dest = str(conn.get("dest", "")).strip()
        line = str(conn.get("line", "")).strip()
        distance = _as_distance(conn.get("distance"))
        if not source or not dest or source == dest:
            continue
        if distance is None or distance <= 0:
            continue
        network.add_station(source, [line] if line else [])
        network.add_station(dest, [line] if line else [])
        network.add_connection(source, dest, distance, line)

    return network
