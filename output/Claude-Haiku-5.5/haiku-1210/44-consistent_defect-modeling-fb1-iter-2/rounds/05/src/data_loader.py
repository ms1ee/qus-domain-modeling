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
    """Load the subway dataset and return its JSON content as a dictionary.

    The top-level object must be a JSON object. Missing 'stations' or
    'connections' lists are treated as empty so that the rest of the
    program can still run; malformed records are skipped by build_graph.

    Raises:
        FileNotFoundError: if the file does not exist.
        ValueError: if the file is not valid JSON or the top level is not an object.
    """
    if not os.path.isfile(path):
        raise FileNotFoundError(f"subway data file not found: {path}")
    with open(path, "r", encoding="utf-8") as handle:
        try:
            data = json.load(handle)
        except json.JSONDecodeError as exc:
            raise ValueError(f"subway data file is not valid JSON: {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError("subway data must be a JSON object")
    data.setdefault("stations", [])
    data.setdefault("connections", [])
    return data


def _text(value: Any) -> str:
    """Return a stripped string for a value, or an empty string if it is not text."""
    return value.strip() if isinstance(value, str) else ""


def _distance(value: Any) -> float:
    """Return a numeric distance in meters, or raise ValueError if it is unusable."""
    if isinstance(value, bool):
        raise ValueError("boolean distance")
    if isinstance(value, (int, float)):
        number = value
    else:
        number = float(str(value).strip())
    if number != number or number < 0:  # NaN or negative
        raise ValueError("invalid distance")
    return number


def build_graph(data: Dict[str, Any]) -> Graph:
    """Build a Graph from a dataset dictionary.

    Stations are numbered in the order they first appear (station list first,
    then connection endpoints). Every connection is a bidirectional track, so
    it is added in both directions. Duplicate connections (same endpoints,
    same line, in either order), self-loops and malformed records are skipped.
    """
    graph = Graph()

    for record in data.get("stations", []) or []:
        if not isinstance(record, dict):
            continue
        name = _text(record.get("name"))
        if not name:
            continue
        if not graph.has_station(name):
            graph.add_station(name, graph.next_number())
        lines = record.get("lines", []) or []
        if isinstance(lines, list):
            for line in lines:
                if isinstance(line, str) and line.strip():
                    graph.add_station_line(name, line)

    seen = set()
    for conn in data.get("connections", []) or []:
        if not isinstance(conn, dict):
            continue
        source = _text(conn.get("source"))
        dest = _text(conn.get("dest"))
        line = _text(conn.get("line"))
        if not source or not dest or source == dest:
            continue
        try:
            distance = _distance(conn.get("distance"))
        except (TypeError, ValueError):
            continue

        for name in (source, dest):
            if not graph.has_station(name):
                graph.add_station(name, graph.next_number())
            if line:
                graph.add_station_line(name, line)

        key = (frozenset((source, dest)), line)
        if key in seen:
            continue
        seen.add(key)
        a = graph.number_of(source)
        b = graph.number_of(dest)
        graph.add_edge(Edge(a, b, distance, line))
        graph.add_edge(Edge(b, a, distance, line))
    return graph


def load_graph(path: str = DATA_FILE_PATH) -> Graph:
    """Load the dataset from ``path`` and return the resulting network graph."""
    return build_graph(load_subway_data(path))
