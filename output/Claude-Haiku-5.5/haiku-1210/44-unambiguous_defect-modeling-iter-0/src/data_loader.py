"""Loading of the Beijing Subway dataset and construction of the network graph."""

import json
import os
from typing import Any, Dict

from models import Edge, Graph

DATA_FILE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                              "subway_data.json")


class DataLoadError(Exception):
    """Raised when the subway dataset cannot be read or is malformed."""


def validate_structure(data: Any) -> None:
    """Check the top-level structure of the dataset.

    Raises:
        DataLoadError: if the data is not a dict with 'stations' and
            'connections' lists.
    """
    if not isinstance(data, dict):
        raise DataLoadError("Subway data must be a JSON object")
    for key in ("stations", "connections"):
        if not isinstance(data.get(key), list):
            raise DataLoadError(f"Missing or invalid '{key}' list in subway data")


def load_subway_data(path: str = DATA_FILE_PATH) -> dict:
    """Load and return the JSON content of the subway data file.

    Args:
        path: Path to the JSON file. Defaults to src/subway_data.json.

    Returns:
        The parsed dataset as a dictionary.

    Raises:
        DataLoadError: if the file is missing, unreadable or malformed.
    """
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except FileNotFoundError as exc:
        raise DataLoadError(f"Data file not found: {path}") from exc
    except json.JSONDecodeError as exc:
        raise DataLoadError(f"Data file is not valid JSON: {path} ({exc})") from exc
    except OSError as exc:
        raise DataLoadError(f"Cannot read data file {path}: {exc}") from exc
    validate_structure(data)
    return data


def station_number_for(index: int) -> str:
    """Build the station number for the given 1-based registration index."""
    return f"S{index:03d}"


def _clean_name(value: Any) -> str:
    """Normalize a station or line name read from the dataset."""
    if not isinstance(value, str):
        return ""
    return " ".join(value.replace("\u3000", " ").split())


def build_graph(data: Dict[str, Any]) -> Graph:
    """Construct the weighted undirected network graph from the dataset.

    Steps:
        1. Register every declared station and its lines.
        2. Register connection endpoints missing from the station list and
           make sure each connection's line serves both endpoints.
        3. Add one undirected edge per connection.

    Args:
        data: Dataset dictionary with 'stations' and 'connections' lists.

    Returns:
        A fully populated Graph.

    Raises:
        DataLoadError: if the dataset contains invalid entries.
    """
    validate_structure(data)
    graph = Graph()

    # Pass 1: declared stations.
    for entry in data["stations"]:
        if not isinstance(entry, dict):
            raise DataLoadError("Each station entry must be a JSON object")
        name = _clean_name(entry.get("name"))
        if not name:
            raise DataLoadError("Station entry without a valid name")
        if not graph.has_station(name):
            graph.register_station(name, station_number_for(graph.node_count + 1))
        for line in entry.get("lines") or []:
            graph.add_station_line(name, _clean_name(line))

    # Pass 2: connection endpoints and their lines.
    for conn in data["connections"]:
        if not isinstance(conn, dict):
            raise DataLoadError("Each connection entry must be a JSON object")
        line = _clean_name(conn.get("line"))
        if not line:
            raise DataLoadError("Connection entry without a valid line name")
        for key in ("source", "dest"):
            name = _clean_name(conn.get(key))
            if not name:
                raise DataLoadError(f"Connection entry with invalid '{key}'")
            if not graph.has_station(name):
                graph.register_station(name, station_number_for(graph.node_count + 1))
            graph.add_station_line(name, line)

    # Pass 3: edges.
    for conn in data["connections"]:
        distance = conn.get("distance")
        if isinstance(distance, bool) or not isinstance(distance, (int, float)):
            raise DataLoadError(f"Connection distance must be numeric: {conn}")
        source = _clean_name(conn.get("source"))
        dest = _clean_name(conn.get("dest"))
        line = _clean_name(conn.get("line"))
        try:
            edge = Edge(graph.number_of(source), graph.number_of(dest), distance, line)
            graph.add_edge(edge)
        except (ValueError, KeyError, TypeError) as exc:
            raise DataLoadError(
                f"Invalid connection {source} -> {dest} on {line}: {exc}") from exc

    return graph
