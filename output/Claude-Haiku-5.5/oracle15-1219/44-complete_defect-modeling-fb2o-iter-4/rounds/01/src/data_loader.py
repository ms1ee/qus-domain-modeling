"""Loading and building the Beijing Subway network.

The network is stored in ``subway_data.json`` located next to this module:
  {"stations": [{"name": str, "lines": [str]}],
   "connections": [{"source": str, "dest": str, "distance": int, "line": str}]}
"""

from __future__ import annotations

import json
import os
from typing import Dict, Iterable, List, Optional

from models import Edge, Graph, clean_name

DATA_FILE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "subway_data.json")


def load_subway_data(path: str = DATA_FILE_PATH) -> dict:
    """Load and return the JSON content of the subway data file.

    Raises OSError if the file cannot be read and ValueError if the content
    is not a JSON object with ``stations`` and ``connections`` lists.
    """
    with open(path, "r", encoding="utf-8") as handle:
        data = json.load(handle)
    if not isinstance(data, dict):
        raise ValueError("subway data must be a JSON object")
    if not isinstance(data.get("stations"), list) or not isinstance(data.get("connections"), list):
        raise ValueError("subway data must contain 'stations' and 'connections' lists")
    return data


def build_graph(data: dict) -> Graph:
    """Build a weighted undirected ``Graph`` from the loaded subway data.

    Station numbers are assigned in the order stations first appear
    (stations list first, then any extra station names found in connections).
    Stations that appear only in connections are added automatically and the
    connection line is recorded for both of its endpoints.
    """
    stations = data.get("stations", [])
    connections = data.get("connections", [])

    order: List[str] = []
    lines_by_station: Dict[str, List[str]] = {}

    def ensure_station(name: str) -> None:
        if name not in lines_by_station:
            order.append(name)
            lines_by_station[name] = []

    def add_line(name: str, line: str) -> None:
        if line and line not in lines_by_station[name]:
            lines_by_station[name].append(line)

    for item in stations:
        name = clean_name(item.get("name"))
        if not name:
            raise ValueError("station entry without a name")
        ensure_station(name)
        for line in item.get("lines", []):
            add_line(name, clean_name(line))

    for conn in connections:
        src = clean_name(conn.get("source"))
        dst = clean_name(conn.get("dest"))
        line = clean_name(conn.get("line"))
        if not src or not dst:
            raise ValueError("connection with an empty endpoint")
        ensure_station(src)
        ensure_station(dst)
        add_line(src, line)
        add_line(dst, line)

    graph = Graph()
    for number, name in enumerate(order):
        graph.register_station(name, number)
        graph.set_station_lines(name, lines_by_station[name])

    for conn in connections:
        src = clean_name(conn.get("source"))
        dst = clean_name(conn.get("dest"))
        line = clean_name(conn.get("line"))
        distance = conn.get("distance")
        if distance is None:
            raise ValueError(f"connection {src}-{dst} has no distance")
        graph.add_edge(
            Edge(graph.get_number(src), graph.get_number(dst), float(distance), line)
        )
    return graph


def resolve_station_name(known_names: Iterable[str], raw_name) -> Optional[str]:
    """Return the official station name matching ``raw_name`` or None.

    Matching first tries the cleaned name exactly, then ignores case.
    """
    known = list(known_names)
    cleaned = clean_name(raw_name)
    if not cleaned:
        return None
    if cleaned in known:
        return cleaned
    lowered = cleaned.lower()
    for name in known:
        if name.lower() == lowered:
            return name
    return None
