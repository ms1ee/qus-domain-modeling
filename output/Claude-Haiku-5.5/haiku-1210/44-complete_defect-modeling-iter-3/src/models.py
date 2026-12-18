"""Core domain models for the Beijing Subway fare calculation system.

Contains the weighted undirected graph structure, edges (connections between
adjacent stations), and the data classes that describe queries, routes,
stations, lines and path summaries.
"""

from dataclasses import dataclass, field
from typing import Dict, List, Optional


class Edge:
    """A weighted, undirected connection between two adjacent stations.

    Attributes:
        source: Station number of one endpoint.
        dest: Station number of the other endpoint.
        distance: Actual distance between the stations in meters.
        line: Name of the subway line operating this connection.
    """

    __slots__ = ("source", "dest", "distance", "line")

    def __init__(self, source: str, dest: str, distance: float, line: str):
        if distance < 0:
            raise ValueError(f"Edge distance must be non-negative, got {distance!r}")
        self.source = source
        self.dest = dest
        self.distance = distance
        self.line = line

    @property
    def weight(self) -> float:
        """Edge weight used by shortest-path algorithms (equals the distance)."""
        return self.distance

    def other(self, node: str) -> str:
        """Return the endpoint opposite to ``node``.

        Raises:
            ValueError: If ``node`` is not an endpoint of this edge.
        """
        if node == self.source:
            return self.dest
        if node == self.dest:
            return self.source
        raise ValueError(f"Node {node!r} is not an endpoint of {self!r}")

    def __repr__(self) -> str:
        return f"Edge({self.source!r}, {self.dest!r}, {self.distance!r}, {self.line!r})"


class Graph:
    """Weighted undirected graph of subway stations.

    Station numbers are assigned by the caller (see ``SubwayNetwork``).
    The graph keeps an adjacency list mapping each station number to the
    edges incident to it, plus a mapping from station names to the lines
    serving them.

    Attributes:
        station_lines: Dictionary mapping station name to the list of line
            names serving that station.
    """

    def __init__(self):
        self._adjacency: Dict[str, List[Edge]] = {}
        self._edges: List[Edge] = []
        self.station_lines: Dict[str, List[str]] = {}

    @property
    def node_count(self) -> int:
        """Number of stations (nodes) in the graph."""
        return len(self._adjacency)

    @property
    def edge_count(self) -> int:
        """Number of connections (edges) in the graph."""
        return len(self._edges)

    def add_node(self, node: str) -> None:
        """Add a station node if it does not already exist."""
        self._adjacency.setdefault(node, [])

    def has_node(self, node: str) -> bool:
        """Return True if the station number exists in the graph."""
        return node in self._adjacency

    def set_station_lines(self, station_name: str, lines: List[str]) -> None:
        """Record the lines serving a station (keyed by station name)."""
        self.station_lines[station_name] = list(lines)

    def get_station_lines(self, station_name: str) -> List[str]:
        """Return a copy of the lines serving a station name."""
        return list(self.station_lines.get(station_name, []))

    def add_edge(self, edge: Edge) -> None:
        """Add an undirected edge, registering both endpoints as nodes."""
        self.add_node(edge.source)
        self.add_node(edge.dest)
        self._adjacency[edge.source].append(edge)
        if edge.dest != edge.source:
            self._adjacency[edge.dest].append(edge)
        self._edges.append(edge)

    def adjacent(self, node: str) -> List[Edge]:
        """Return the edges incident to ``node`` (read-only use expected)."""
        return self._adjacency.get(node, [])

    def find_edges(self, a: str, b: str) -> List[Edge]:
        """Return all edges directly connecting ``a`` and ``b``."""
        return [edge for edge in self._adjacency.get(a, []) if edge.other(a) == b]

    def nodes(self) -> List[str]:
        """Return all station numbers in the graph."""
        return list(self._adjacency.keys())

    def edges(self) -> List[Edge]:
        """Return all unique edges in the graph."""
        return list(self._edges)


@dataclass
class Station:
    """Station description used for reporting."""

    name: str
    station_number: str
    is_transfer: bool = False


@dataclass
class Line:
    """Subway line description."""

    name: str
    station_names: List[str] = field(default_factory=list)


@dataclass
class Query:
    """A passenger query specifying start, end and routing options."""

    start_station: str
    end_station: str
    mode: str = "shortest_distance"
    max_transfers: Optional[int] = None
    line_preference: Optional[str] = None


@dataclass
class Segment:
    """A contiguous ride on a single line within a route."""

    line: str
    stations: List[str] = field(default_factory=list)


@dataclass
class TransferInfo:
    """A transfer point where the passenger changes from one line to another."""

    station: str
    from_line: str
    to_line: str


@dataclass
class Route:
    """A computed route together with its derived travel information."""

    stations: List[str]
    station_numbers: List[str]
    edges: List[Edge]
    segments: List[Segment]
    transfers: List[TransferInfo]
    total_distance_m: float
    transfer_count: int
    lines: List[str]
    fare_yuan: int
    estimated_time_min: float


@dataclass
class PathSummary:
    """Key figures extracted from a route for summaries."""

    total_distance_km: float
    total_fare_yuan: int
    transfer_count: int
    estimated_time_minutes: float
