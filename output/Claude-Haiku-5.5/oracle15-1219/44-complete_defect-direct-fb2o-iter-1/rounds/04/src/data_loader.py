"""
Loading of the Beijing Subway network dataset and construction of the graph.

The dataset is stored in ``subway_data.json`` next to this module with the
structure::

    {"stations": [{"name": str, "lines": [str]}],
     "connections": [{"source": str, "dest": str, "distance": int, "line": str}]}
"""

import json
import os

from models import Edge, Graph


DATA_FILE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "subway_data.json")


class DataLoadError(Exception):
    """Raised when the subway dataset is malformed."""


def load_subway_data(path=DATA_FILE_PATH):
    """Load and minimally validate the subway dataset.

    Args:
        path: path to the JSON file.

    Returns:
        dict: the JSON content with ``stations`` and ``connections`` lists.

    Raises:
        OSError: if the file cannot be read.
        DataLoadError: if the JSON structure is invalid.
    """
    with open(path, "r", encoding="utf-8") as fh:
        try:
            data = json.load(fh)
        except json.JSONDecodeError as exc:
            raise DataLoadError(f"Invalid JSON in {path}: {exc}") from exc

    if not isinstance(data, dict):
        raise DataLoadError("Subway data must be a JSON object")
    for key in ("stations", "connections"):
        if key not in data or not isinstance(data[key], list):
            raise DataLoadError(f"Subway data is missing the list '{key}'")
    return data


def build_network(data):
    """Build the weighted graph and the station name/number mappings.

    Station numbers are assigned sequentially in the order stations are first
    seen (station list first, then connection endpoints).

    Args:
        data: dict returned by ``load_subway_data``.

    Returns:
        tuple: ``(graph, station_to_number, number_to_name)``.
    """
    graph = Graph()
    station_to_number = {}
    number_to_name = {}

    def register(name, lines):
        if name not in station_to_number:
            number = len(station_to_number)
            station_to_number[name] = number
            number_to_name[number] = name
            graph.add_vertex(number)
            graph.set_station_lines(name, lines)
        else:
            current = list(graph.station_lines.get(name, []))
            for line in lines:
                if line not in current:
                    current.append(line)
            graph.set_station_lines(name, current)
        return station_to_number[name]

    for station in data["stations"]:
        register(station["name"], station.get("lines", []))

    for conn in data["connections"]:
        src = register(conn["source"], [conn["line"]])
        dst = register(conn["dest"], [conn["line"]])
        graph.add_edge(Edge(src, dst, int(conn["distance"]), conn["line"]))

    return graph, station_to_number, number_to_name
