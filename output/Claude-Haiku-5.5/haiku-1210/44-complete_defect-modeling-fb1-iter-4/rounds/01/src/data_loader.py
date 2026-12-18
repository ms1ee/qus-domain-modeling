"""Loading of the Beijing Subway dataset and construction of the network graph.

The dataset is stored in ``subway_data.json`` next to this module and has the form::

    {"stations": [{"name": str, "lines": [str]}],
     "connections": [{"source": str, "dest": str, "distance": int, "line": str}]}

Station numbers are assigned here (not by ``Graph``) in order of first appearance.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from typing import Any, Dict, List

try:
    from src.models import Edge, Graph
except ImportError:  # pragma: no cover - when imported as a top-level module under src/
    from models import Edge, Graph  # type: ignore

# Absolute path of subway_data.json, valid regardless of the working directory.
DATA_FILE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "subway_data.json")


class DataLoadError(Exception):
    """Raised when the subway dataset cannot be read or has an invalid structure."""


@dataclass
class Network:
    """Bundle of the graph and the station name/number lookup tables."""

    graph: Graph
    name_to_number: Dict[str, str]
    number_to_name: Dict[str, str]

    def lines_of(self, station_name: str) -> List[str]:
        """Return the lines serving a station (by name)."""
        return list(self.graph.station_lines.get(station_name, []))


def load_subway_data(path: str = DATA_FILE_PATH) -> dict:
    """Read and structurally validate the subway JSON file.

    Returns the parsed JSON content as a dictionary.
    Raises DataLoadError if the file is missing, malformed or incomplete.
    """
    try:
        with open(path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
    except FileNotFoundError as exc:
        raise DataLoadError(f"data file not found: {path}") from exc
    except json.JSONDecodeError as exc:
        raise DataLoadError(f"data file is not valid JSON: {exc}") from exc
    except OSError as exc:
        raise DataLoadError(f"cannot read data file: {exc}") from exc

    if not isinstance(data, dict):
        raise DataLoadError("top-level JSON value must be an object")
    stations = data.get("stations")
    connections = data.get("connections")
    if not isinstance(stations, list) or not isinstance(connections, list):
        raise DataLoadError("'stations' and 'connections' must both be lists")

    for index, station in enumerate(stations):
        if not isinstance(station, dict):
            raise DataLoadError(f"station #{index} must be an object")
        name = station.get("name")
        if not isinstance(name, str) or not name.strip():
            raise DataLoadError(f"station #{index} has no valid 'name'")
        lines = station.get("lines", [])
        if not isinstance(lines, list):
            raise DataLoadError(f"station '{name}' has invalid 'lines'")

    for index, connection in enumerate(connections):
        if not isinstance(connection, dict):
            raise DataLoadError(f"connection #{index} must be an object")
        for key in ("source", "dest", "distance", "line"):
            if key not in connection:
                raise DataLoadError(f"connection #{index} is missing '{key}'")

    return data


def build_network(data: Dict[str, Any]) -> Network:
    """Build the weighted undirected graph and lookup tables from raw dataset content.

    Invalid connections (self loops, negative or non-numeric distances) are skipped here;
    they are reported by the data integrity check.
    """
    name_to_number: Dict[str, str] = {}
    number_to_name: Dict[str, str] = {}
    lines_by_name: Dict[str, List[str]] = {}

    def register(name: str, lines: Any = ()) -> str:
        name = str(name).strip()
        if name not in name_to_number:
            number = f"{len(name_to_number) + 1:04d}"
            name_to_number[name] = number
            number_to_name[number] = name
            lines_by_name[name] = []
        for line in lines or ():
            line = str(line)
            if line not in lines_by_name[name]:
                lines_by_name[name].append(line)
        return name_to_number[name]

    stations = data.get("stations", [])
    connections = data.get("connections", [])

    for station in stations:
        register(station["name"], station.get("lines", []))
    for connection in connections:
        register(connection["source"])
        register(connection["dest"])

    graph = Graph()
    for number in number_to_name:
        graph.add_node(number)
    for name, lines in lines_by_name.items():
        graph.set_station_lines(name, lines)

    for connection in connections:
        src = name_to_number[str(connection["source"]).strip()]
        dst = name_to_number[str(connection["dest"]).strip()]
        try:
            distance = float(connection["distance"])
            edge = Edge(src, dst, distance, str(connection["line"]))
        except (TypeError, ValueError):
            continue  # invalid connection, reported by integrity check
        graph.add_edge(edge)

    return Network(graph=graph, name_to_number=name_to_number, number_to_name=number_to_name)
