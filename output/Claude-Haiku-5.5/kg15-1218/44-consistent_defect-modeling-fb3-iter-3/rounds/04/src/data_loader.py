"""
Data loading utilities for the Beijing Subway network.

The dataset is read from ``subway_data.json`` located next to this module, so
it can be loaded from any working directory. ``build_graph`` converts the raw
JSON content into a :class:`models.Graph` whose station numbers are assigned
here (the caller), as required by the Graph model.

Direction handling: every connection listed in the data is added as a directed
edge in the listed direction. If the reverse direction of a connection is not
listed explicitly, it is added automatically with the same distance and line,
so that the network remains traversable in both directions for the common case
where the data lists one direction per segment.
"""

import json
import os
from typing import Any, Dict

from models import Edge, Graph

# Absolute path of the subway dataset, valid regardless of the working directory.
DATA_FILE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "subway_data.json")


class DataLoadError(Exception):
    """Raised when the subway dataset cannot be read or is malformed."""


def validate_subway_data(data: Any) -> Dict[str, Any]:
    """
    Validate the top-level structure of the subway dataset.

    Args:
        data: Parsed JSON content.

    Returns:
        The same data object when valid.

    Raises:
        DataLoadError: If the structure does not match the expected schema.
    """
    if not isinstance(data, dict):
        raise DataLoadError("Subway data must be a JSON object")
    for key in ("stations", "connections"):
        if not isinstance(data.get(key), list):
            raise DataLoadError(f"Subway data is missing a valid '{key}' list")
    return data


def load_subway_data(path: str = DATA_FILE_PATH) -> Dict[str, Any]:
    """
    Load the subway dataset from a JSON file.

    Args:
        path: Path of the JSON file. Defaults to ``DATA_FILE_PATH``.

    Returns:
        The JSON content as a dictionary.

    Raises:
        DataLoadError: If the file is missing, unreadable, or malformed.
    """
    if not os.path.isfile(path):
        raise DataLoadError(f"Subway data file not found: {path}")
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except json.JSONDecodeError as exc:
        raise DataLoadError(f"Subway data file is not valid JSON: {exc}") from exc
    except OSError as exc:
        raise DataLoadError(f"Cannot read subway data file: {exc}") from exc
    return validate_subway_data(data)


def _require_text(entry: Dict[str, Any], key: str) -> str:
    """Return a non-empty string field from a dataset entry or raise DataLoadError."""
    value = entry.get(key)
    if not isinstance(value, str) or not value.strip():
        raise DataLoadError(f"Invalid or missing '{key}' in entry: {entry}")
    return value.strip()


def _ensure_station(graph: Graph, name: str) -> int:
    """Register a station in the graph if needed and return its number."""
    if not graph.has_station(name):
        graph.register_station(name, graph.station_count())
    return graph.number_of(name)


def build_graph(data: Dict[str, Any]) -> Graph:
    """
    Build the weighted graph from the raw dataset.

    Args:
        data: Dataset dictionary with ``stations`` and ``connections`` lists.

    Returns:
        A populated :class:`models.Graph`.

    Raises:
        DataLoadError: If an entry is malformed.
    """
    validate_subway_data(data)
    graph = Graph()

    # Stations and their line affiliations.
    for entry in data["stations"]:
        if not isinstance(entry, dict):
            raise DataLoadError(f"Invalid station entry: {entry}")
        name = _require_text(entry, "name")
        _ensure_station(graph, name)
        for line in entry.get("lines", []) or []:
            graph.add_station_line(name, str(line))

    # Connections (directed as listed).
    listed_pairs = set()
    parsed_connections = []
    for conn in data["connections"]:
        if not isinstance(conn, dict):
            raise DataLoadError(f"Invalid connection entry: {conn}")
        source_name = _require_text(conn, "source")
        dest_name = _require_text(conn, "dest")
        line = _require_text(conn, "line")
        distance = conn.get("distance")
        if isinstance(distance, bool) or not isinstance(distance, (int, float)) or distance <= 0:
            raise DataLoadError(f"Invalid distance in connection {source_name} -> {dest_name}")

        source_no = _ensure_station(graph, source_name)
        dest_no = _ensure_station(graph, dest_name)
        graph.add_station_line(source_name, line)
        graph.add_station_line(dest_name, line)
        graph.add_edge(Edge(source_no, dest_no, float(distance), line))

        listed_pairs.add((source_name, dest_name))
        parsed_connections.append((source_name, dest_name, float(distance), line))

    # Add the reverse direction for segments whose reverse was not listed.
    for source_name, dest_name, distance, line in parsed_connections:
        if (dest_name, source_name) not in listed_pairs:
            graph.add_edge(
                Edge(graph.number_of(dest_name), graph.number_of(source_name), distance, line)
            )

    return graph
