"""Loading of the Beijing Subway network dataset (subway_data.json)."""

from __future__ import annotations

import json
import os
from typing import Any, Dict

try:
    from .models import Edge, Graph
except ImportError:  # imported as a top-level module (src/ on sys.path)
    from models import Edge, Graph

# Absolute path of src/subway_data.json, valid regardless of the working directory.
DATA_FILE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "subway_data.json")


def load_subway_data(path: str = DATA_FILE_PATH) -> Dict[str, Any]:
    """Load and structurally validate the subway dataset.

    Args:
        path: path of the JSON file.

    Returns:
        The parsed JSON content as a dictionary.

    Raises:
        OSError: if the file cannot be read.
        ValueError: if the JSON is malformed or does not follow the expected schema.
    """
    if not os.path.isfile(path):
        raise FileNotFoundError(f"subway data file not found: {path}")
    with open(path, "r", encoding="utf-8") as handle:
        try:
            data = json.load(handle)
        except json.JSONDecodeError as exc:
            raise ValueError(f"subway data file is not valid JSON: {exc}") from exc
    _validate_structure(data)
    return data


def _validate_structure(data: Any) -> None:
    """Check the schema of the dataset, raising ValueError on the first problem."""
    if not isinstance(data, dict):
        raise ValueError("subway data must be a JSON object")
    stations = data.get("stations")
    connections = data.get("connections")
    if not isinstance(stations, list) or not isinstance(connections, list):
        raise ValueError("subway data must contain 'stations' and 'connections' lists")

    for index, record in enumerate(stations):
        if not isinstance(record, dict):
            raise ValueError(f"station record {index} is not an object")
        name = record.get("name")
        if not isinstance(name, str) or not name.strip():
            raise ValueError(f"station record {index} has an invalid 'name'")
        lines = record.get("lines", [])
        if not isinstance(lines, list) or not all(isinstance(x, str) for x in lines):
            raise ValueError(f"station '{name}' has an invalid 'lines' list")

    for index, conn in enumerate(connections):
        if not isinstance(conn, dict):
            raise ValueError(f"connection record {index} is not an object")
        for key in ("source", "dest", "line"):
            value = conn.get(key)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"connection record {index} has an invalid '{key}'")
        distance = conn.get("distance")
        if isinstance(distance, bool) or not isinstance(distance, (int, float)):
            raise ValueError(f"connection record {index} has an invalid 'distance'")
        if distance < 0:
            raise ValueError(f"connection record {index} has a negative distance")
        if conn["source"].strip() == conn["dest"].strip():
            raise ValueError(f"connection record {index} connects a station to itself")


def build_graph(data: Dict[str, Any]) -> Graph:
    """Build a Graph from a validated dataset dictionary.

    Stations are numbered in the order they first appear (station list first,
    then connection endpoints). Every connection is a bidirectional track, so
    it is added in both directions. Duplicate connections (same endpoints,
    same line, in either order) are ignored.
    """
    graph = Graph()

    for record in data["stations"]:
        name = record["name"].strip()
        if not graph.has_station(name):
            graph.add_station(name, graph.next_number())
        for line in record.get("lines", []):
            graph.add_station_line(name, line)

    seen = set()
    for conn in data["connections"]:
        source = conn["source"].strip()
        dest = conn["dest"].strip()
        line = conn["line"].strip()
        for name in (source, dest):
            if not graph.has_station(name):
                graph.add_station(name, graph.next_number())
            graph.add_station_line(name, line)

        key = (frozenset((source, dest)), line)
        if key in seen:
            continue
        seen.add(key)
        a = graph.number_of(source)
        b = graph.number_of(dest)
        distance = conn["distance"]
        graph.add_edge(Edge(a, b, distance, line))
        graph.add_edge(Edge(b, a, distance, line))
    return graph


def load_graph(path: str = DATA_FILE_PATH) -> Graph:
    """Load the dataset from ``path`` and return the resulting network graph."""
    return build_graph(load_subway_data(path))
