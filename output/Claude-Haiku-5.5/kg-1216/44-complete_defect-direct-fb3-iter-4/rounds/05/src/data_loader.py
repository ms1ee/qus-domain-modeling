"""Loading and building the Beijing Subway network data.

The data source is ``subway_data.json`` located next to this module. The JSON
has the form::

    {"stations": [{"name": str, "lines": [str]}],
     "connections": [{"source": str, "dest": str, "distance": int, "line": str}]}
"""

import json
import os

from models import Edge, Graph

DATA_FILE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "subway_data.json")


class DataLoadError(Exception):
    """Raised when subway data cannot be read or is structurally invalid."""


def load_subway_data(path=DATA_FILE_PATH):
    """Load and minimally validate the subway JSON file.

    Args:
        path: Path to the JSON file. Defaults to ``DATA_FILE_PATH``.

    Returns:
        The parsed JSON content as a dict.

    Raises:
        DataLoadError: If the file is missing, not valid JSON, or malformed.
    """
    try:
        with open(path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
    except FileNotFoundError as exc:
        raise DataLoadError(f"Subway data file not found: {path}") from exc
    except json.JSONDecodeError as exc:
        raise DataLoadError(f"Subway data file is not valid JSON: {exc}") from exc
    except OSError as exc:
        raise DataLoadError(f"Cannot read subway data file: {exc}") from exc

    if not isinstance(data, dict):
        raise DataLoadError("Subway data must be a JSON object")
    if not isinstance(data.get("stations"), list):
        raise DataLoadError("Subway data must contain a 'stations' list")
    if not isinstance(data.get("connections"), list):
        raise DataLoadError("Subway data must contain a 'connections' list")
    for station in data["stations"]:
        if not isinstance(station, dict) or not isinstance(station.get("name"), str):
            raise DataLoadError(f"Invalid station entry: {station!r}")
    for conn in data["connections"]:
        if not isinstance(conn, dict):
            raise DataLoadError(f"Invalid connection entry: {conn!r}")
        for key in ("source", "dest", "distance", "line"):
            if key not in conn:
                raise DataLoadError(f"Connection {conn!r} is missing field '{key}'")
    return data


def save_subway_data(data, path=DATA_FILE_PATH):
    """Write subway data back to a JSON file (UTF-8, pretty printed)."""
    try:
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(data, fh, ensure_ascii=False, indent=2)
            fh.write("\n")
    except OSError as exc:
        raise DataLoadError(f"Cannot write subway data file: {exc}") from exc


def collect_line_names(data):
    """Return a sorted list of every line name found in the data."""
    names = set()
    for station in data.get("stations", []):
        for line in station.get("lines", []):
            names.add(line)
    for conn in data.get("connections", []):
        names.add(conn["line"])
    return sorted(names)


def build_network(data):
    """Build the weighted graph from the raw subway data.

    Station numbers are assigned in order of first appearance (stations list
    first, then any station only referenced by connections). Stations that
    appear on several lines are single vertices, which is how transfer
    stations are modelled. Lines referenced by connections are merged into the
    station's line list if missing.

    Args:
        data: Dict as returned by ``load_subway_data``.

    Returns:
        A tuple ``(graph, station_to_number)`` where ``graph`` is a ``Graph``
        and ``station_to_number`` maps station names to integer numbers.

    Raises:
        DataLoadError: If the data cannot be converted into a valid graph.
    """
    lines_by_station = {}
    order = []

    def register(name, lines):
        if name not in lines_by_station:
            lines_by_station[name] = []
            order.append(name)
        for line in lines:
            if line not in lines_by_station[name]:
                lines_by_station[name].append(line)

    for station in data.get("stations", []):
        register(station["name"], station.get("lines", []))
    connections = data.get("connections", [])
    for conn in connections:
        register(conn["source"], [conn["line"]])
        register(conn["dest"], [conn["line"]])

    station_to_number = {name: index for index, name in enumerate(order)}
    graph = Graph()
    for name in order:
        graph.add_vertex(station_to_number[name])
        graph.set_station_lines(name, lines_by_station[name])

    for conn in connections:
        distance = conn["distance"]
        if isinstance(distance, bool) or not isinstance(distance, (int, float)):
            raise DataLoadError(f"Distance must be a number: {conn!r}")
        try:
            graph.add_edge(Edge(
                station_to_number[conn["source"]],
                station_to_number[conn["dest"]],
                distance,
                conn["line"],
            ))
        except ValueError as exc:
            raise DataLoadError(f"Invalid connection {conn!r}: {exc}") from exc

    return graph, station_to_number
