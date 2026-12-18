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


DATA_FILE_PATH = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "subway_data.json"
)


def load_subway_data(path=DATA_FILE_PATH):
    """Read the subway dataset from a JSON file and return its content as a dict.

    Raises OSError when the file cannot be read and ValueError when the
    content is not a JSON object.
    """
    with open(path, "r", encoding="utf-8") as fh:
        data = json.load(fh)
    if not isinstance(data, dict):
        raise ValueError("Subway data file must contain a JSON object")
    data.setdefault("stations", [])
    data.setdefault("connections", [])
    return data


def build_graph(data):
    """Build a weighted undirected Graph from the dataset dictionary.

    Station numbers are assigned here (the caller) in the order the stations
    appear in the dataset. Connections that reference unknown stations are
    skipped; the data integrity checker reports them.
    """
    graph = Graph()

    for station in data.get("stations", []):
        name = station.get("name")
        if not name or name in graph.station_to_number:
            continue
        number = len(graph.station_to_number)
        graph.station_to_number[name] = number
        graph.number_to_station[number] = name
        graph.set_station_lines(name, station.get("lines", []))
        graph.add_vertex(number)

    for conn in data.get("connections", []):
        source_name = conn.get("source")
        dest_name = conn.get("dest")
        if source_name not in graph.station_to_number:
            continue
        if dest_name not in graph.station_to_number:
            continue
        try:
            distance = conn["distance"]
            line = conn["line"]
        except KeyError:
            continue
        graph.add_edge(
            Edge(
                graph.station_to_number[source_name],
                graph.station_to_number[dest_name],
                distance,
                line,
            )
        )
    return graph


def _normalize_name(text):
    """Normalize a station name for lenient matching (case, spaces, '站' suffix)."""
    key = "".join(str(text).split()).lower()
    if len(key) > 1 and key.endswith("站"):
        key = key[:-1]
    return key


def resolve_station_name(graph, text):
    """Return the official station name matching user input, or None.

    Exact matches are preferred; otherwise a normalized comparison is used.
    """
    if not text:
        return None
    if text in graph.station_to_number:
        return text
    target = _normalize_name(text)
    for name in graph.station_to_number:
        if _normalize_name(name) == target:
            return name
    return None
