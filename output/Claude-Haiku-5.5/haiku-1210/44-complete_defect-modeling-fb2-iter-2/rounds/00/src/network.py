"""Builds the weighted subway graph from the dataset and resolves station names."""

from .data_loader import DataError
from .models import Edge, Graph


def clean_name(name):
    """Collapse internal whitespace and strip a name (keeps original casing)."""
    return " ".join(str(name).split())


def normalize_name(name):
    """Normalized form used for case-insensitive, whitespace-insensitive matching."""
    return clean_name(name).casefold()


def build_graph(data):
    """Build a Graph from the raw dataset dict.

    Station numbers are assigned here (0..n-1 in dataset order). Stations listed
    more than once have their line lists merged. Self-loop connections are skipped.

    Raises:
        DataError: if the dataset structure or references are invalid.
    """
    stations = data.get("stations")
    connections = data.get("connections")
    if not isinstance(stations, list) or not isinstance(connections, list):
        raise DataError("Dataset must contain 'stations' and 'connections' lists")

    station_lines = {}
    for entry in stations:
        if not isinstance(entry, dict) or not isinstance(entry.get("name"), str) \
                or not entry["name"].strip():
            raise DataError(f"Invalid station entry: {entry!r}")
        name = clean_name(entry["name"])
        lines = entry.get("lines") or []
        if not isinstance(lines, list):
            raise DataError(f"Station '{name}' has invalid line list")
        bucket = station_lines.setdefault(name, [])
        for line in lines:
            if line not in bucket:
                bucket.append(str(line))

    graph = Graph()
    for number, name in enumerate(station_lines):
        graph.add_station(name, number, station_lines[name])

    for entry in connections:
        if not isinstance(entry, dict):
            raise DataError(f"Invalid connection entry: {entry!r}")
        source = entry.get("source")
        dest = entry.get("dest")
        distance = entry.get("distance")
        line = entry.get("line")
        for station in (source, dest):
            if not isinstance(station, str) or clean_name(station) not in graph.station_to_number:
                raise DataError(f"Connection refers to unknown station '{station}'")
        if not isinstance(distance, (int, float)) or isinstance(distance, bool) or distance <= 0:
            raise DataError(f"Invalid distance {distance!r} between '{source}' and '{dest}'")
        src_name = clean_name(source)
        dst_name = clean_name(dest)
        if src_name == dst_name:
            continue
        graph.add_edge(Edge(graph.station_to_number[src_name],
                            graph.station_to_number[dst_name],
                            float(distance), str(line)))
    return graph


def build_name_index(graph):
    """Map normalized station names to official station names."""
    return {normalize_name(name): name for name in graph.station_to_number}


def resolve_station(raw_name, name_index):
    """Return the official station name for user input, or None if it does not exist."""
    return name_index.get(normalize_name(raw_name))
