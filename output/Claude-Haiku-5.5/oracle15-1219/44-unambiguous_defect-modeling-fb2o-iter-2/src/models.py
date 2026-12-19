"""
Graph data models for the Beijing Subway network.

The network is modelled as a weighted undirected graph. Stations are
identified by integer numbers that are assigned by the caller (see
``data_manager.DataManager``); the graph itself only stores adjacency lists
keyed by those numbers.
"""

from dataclasses import dataclass, field
from typing import Dict, List


@dataclass
class Station:
    """A subway station with its numeric identifier and the lines it serves."""

    id: int
    name: str
    lines: List[str] = field(default_factory=list)

    @property
    def is_transfer_station(self) -> bool:
        """A station is a transfer (interchange) station if it serves more than one line."""
        return len(self.lines) > 1


@dataclass
class Line:
    """A subway line with its code and ordered station sequence."""

    name: str
    code: str
    station_sequence: List[str] = field(default_factory=list)

    @staticmethod
    def make_code(name: str) -> str:
        """Derive a compact code (e.g. 'Line 1' -> 'LINE1') from a line name."""
        return "".join(ch for ch in name if ch.isalnum()).upper()


@dataclass(frozen=True)
class Edge:
    """
    A weighted edge between two stations.

    Attributes:
        source: Station number of the origin endpoint.
        dest: Station number of the destination endpoint.
        distance: Physical distance in meters (used as the edge weight).
        line: Name of the subway line this connection belongs to.
    """

    source: int
    dest: int
    distance: int
    line: str

    @property
    def weight(self) -> float:
        """Edge weight used by shortest-path algorithms (equal to distance in meters)."""
        return float(self.distance)


@dataclass(frozen=True)
class Transfer:
    """A transfer event at a station between two lines."""

    station_name: str
    from_line: str
    to_line: str


class Graph:
    """
    Weighted undirected graph of subway stations.

    Station numbers are assigned by the caller via ``set_station_number``.
    Each undirected edge is stored once in each endpoint's adjacency list.
    """

    def __init__(self) -> None:
        # adjacency lists: station number -> list of outgoing Edge objects
        self.adj: Dict[int, List[Edge]] = {}
        # station name -> lines served by that station
        self.station_lines: Dict[str, List[str]] = {}
        # station name -> station number
        self.station_to_number: Dict[str, int] = {}
        # number of undirected edges added
        self.edge_count: int = 0

    @property
    def vertex_count(self) -> int:
        """Number of vertices (stations) in the graph."""
        return len(self.adj)

    @property
    def number_to_station(self) -> Dict[int, str]:
        """Reverse mapping from station number to station name."""
        return {num: name for name, num in self.station_to_number.items()}

    def add_vertex(self, v: int) -> None:
        """Ensure a vertex exists in the graph."""
        self.adj.setdefault(v, [])

    def has_vertex(self, v: int) -> bool:
        """Return True if the vertex exists."""
        return v in self.adj

    def set_station_number(self, station_name: str, number: int) -> None:
        """Register the number assigned to a station name and create its vertex."""
        self.station_to_number[station_name] = number
        self.add_vertex(number)

    def set_station_lines(self, station_name: str, lines: List[str]) -> None:
        """Record the list of lines served by a station."""
        self.station_lines[station_name] = list(lines)

    def add_edge(self, edge: Edge) -> None:
        """
        Add an undirected weighted edge.

        Raises:
            ValueError: If the edge is a self-loop or has a non-positive distance.
        """
        if edge.source == edge.dest:
            raise ValueError("Self-loop edges are not allowed")
        if edge.distance <= 0:
            raise ValueError(f"Edge distance must be positive, got {edge.distance}")
        self.add_vertex(edge.source)
        self.add_vertex(edge.dest)
        self.adj[edge.source].append(edge)
        self.adj[edge.dest].append(Edge(edge.dest, edge.source, edge.distance, edge.line))
        self.edge_count += 1

    def neighbors(self, v: int) -> List[Edge]:
        """Return a copy of the adjacency list of a vertex."""
        return list(self.adj.get(v, []))

    def vertices(self) -> List[int]:
        """Return all vertex numbers."""
        return list(self.adj.keys())
