"""Graph data structures used to model the Beijing Subway network.

Station numbers (integers) are assigned by the caller (see ``build_network``);
``Graph`` only stores adjacency information and per-station line affiliations.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List

__all__ = ["Edge", "Graph", "SubwayNetwork", "build_network"]


class Edge:
    """A weighted edge between two station numbers.

    Attributes:
        source: Station number where the edge starts.
        dest: Station number where the edge ends.
        distance: Physical distance in meters.
        line: Name of the subway line this connection belongs to.
    """

    __slots__ = ("source", "dest", "distance", "line")

    def __init__(self, source: int, dest: int, distance: int, line: str) -> None:
        if distance < 0:
            raise ValueError(f"edge distance must be non-negative, got {distance}")
        self.source = source
        self.dest = dest
        self.distance = int(distance)
        self.line = line

    @property
    def weight(self) -> int:
        """Edge weight used by shortest path search (equal to the distance in meters)."""
        return self.distance

    def other(self, vertex: int) -> int:
        """Return the endpoint of the edge that is not ``vertex``."""
        if vertex == self.source:
            return self.dest
        if vertex == self.dest:
            return self.source
        raise ValueError(f"vertex {vertex} is not an endpoint of {self!r}")

    def __repr__(self) -> str:
        return f"Edge({self.source}, {self.dest}, {self.distance}, {self.line!r})"


class Graph:
    """Weighted undirected graph stored as adjacency lists.

    Each undirected edge is stored once in each endpoint's adjacency list
    (the reverse copy is oriented from the other endpoint).
    """

    def __init__(self) -> None:
        self._adj: Dict[int, List[Edge]] = {}
        self._edges: List[Edge] = []
        self.station_lines: Dict[str, List[str]] = {}

    # ----- vertices -------------------------------------------------------
    def add_vertex(self, v: int) -> None:
        """Add a vertex (station number) if it does not exist yet."""
        self._adj.setdefault(v, [])

    def has_vertex(self, v: int) -> bool:
        return v in self._adj

    def vertices(self) -> List[int]:
        return list(self._adj.keys())

    # ----- edges ----------------------------------------------------------
    def add_edge(self, edge: Edge) -> None:
        """Add an undirected edge, creating its endpoints when necessary."""
        self.add_vertex(edge.source)
        self.add_vertex(edge.dest)
        self._adj[edge.source].append(edge)
        self._adj[edge.dest].append(Edge(edge.dest, edge.source, edge.distance, edge.line))
        self._edges.append(edge)

    def adjacent(self, v: int) -> List[Edge]:
        """Return the edges leaving vertex ``v`` (empty list if unknown)."""
        return self._adj.get(v, [])

    def edges(self) -> List[Edge]:
        """Return every undirected edge exactly once."""
        return list(self._edges)

    @property
    def vertex_count(self) -> int:
        return len(self._adj)

    @property
    def edge_count(self) -> int:
        return len(self._edges)

    # ----- station line information ----------------------------------------
    def set_station_lines(self, station_name: str, lines: List[str]) -> None:
        """Record the subway lines serving a station (by station name)."""
        self.station_lines[station_name] = list(lines)

    def get_station_lines(self, station_name: str) -> List[str]:
        return list(self.station_lines.get(station_name, []))


@dataclass
class SubwayNetwork:
    """A graph together with the mapping between station names and numbers."""

    graph: Graph
    station_to_number: Dict[str, int] = field(default_factory=dict)
    number_to_station: Dict[int, str] = field(default_factory=dict)

    def station_names(self) -> List[str]:
        """Sorted list of all station names."""
        return sorted(self.station_to_number)

    def lines(self) -> List[str]:
        """Sorted list of all subway line names in the network."""
        names = set()
        for line_list in self.graph.station_lines.values():
            names.update(line_list)
        for edge in self.graph.edges():
            names.add(edge.line)
        return sorted(names)


def build_network(data: Dict[str, Any]) -> SubwayNetwork:
    """Build a weighted graph from the raw dataset.

    Station numbers are assigned sequentially in the order the stations appear
    in the dataset.

    Raises:
        ValueError: On duplicate station names or connections referencing
            unknown stations.
    """
    graph = Graph()
    station_to_number: Dict[str, int] = {}
    number_to_station: Dict[int, str] = {}

    for station in data.get("stations", []):
        name = station["name"]
        if name in station_to_number:
            raise ValueError(f"duplicate station name in dataset: {name!r}")
        number = len(station_to_number)
        station_to_number[name] = number
        number_to_station[number] = name
        graph.add_vertex(number)
        graph.set_station_lines(name, station.get("lines", []))

    for conn in data.get("connections", []):
        src = conn["source"]
        dst = conn["dest"]
        if src not in station_to_number or dst not in station_to_number:
            raise ValueError(f"connection references unknown station: {src!r} -> {dst!r}")
        graph.add_edge(
            Edge(station_to_number[src], station_to_number[dst], int(conn["distance"]), conn["line"])
        )

    return SubwayNetwork(graph, station_to_number, number_to_station)
