"""Domain models and the weighted undirected graph structure.

Station numbers (vertex identifiers) are assigned by the caller (see
``subway_network.SubwayNetwork``); the ``Graph`` only stores them.

This module has no intra-package imports so it can be imported both as
``src.models`` and as the top-level module ``models``.
"""

from dataclasses import dataclass, field
from datetime import datetime
from typing import Dict, List, Optional


@dataclass
class Station:
    """A subway station."""

    name: str
    number: str
    is_transfer: bool = False


@dataclass
class Line:
    """A subway line."""

    name: str
    code: str


class Edge:
    """An undirected, weighted connection between two adjacent stations.

    Attributes:
        source: Station number of one endpoint.
        dest: Station number of the other endpoint.
        distance: Actual distance in meters (used as the edge weight).
        line: Name of the subway line operating this connection.
    """

    __slots__ = ("source", "dest", "distance", "line")

    def __init__(self, source: str, dest: str, distance: float, line: str) -> None:
        self.source = source
        self.dest = dest
        self.distance = distance
        self.line = line

    @property
    def weight(self) -> float:
        """Edge weight used by shortest path algorithms (meters)."""
        return float(self.distance)

    def other(self, node: str) -> str:
        """Return the endpoint opposite to ``node``.

        Raises:
            ValueError: If ``node`` is not an endpoint of this edge.
        """
        if node == self.source:
            return self.dest
        if node == self.dest:
            return self.source
        raise ValueError(f"Vertex {node!r} is not an endpoint of edge {self!r}")

    def __repr__(self) -> str:
        return (f"Edge({self.source!r}, {self.dest!r}, "
                f"distance={self.distance!r}, line={self.line!r})")


class Graph:
    """Weighted undirected graph implemented with adjacency lists.

    Attributes:
        station_lines: Mapping from station name to the list of line names
            serving that station (used to detect transfer stations).
    """

    def __init__(self) -> None:
        self._adjacency: Dict[str, List[Edge]] = {}
        self._edge_count: int = 0
        self.station_lines: Dict[str, List[str]] = {}

    # ------------------------------------------------------------------ #
    # Size information
    # ------------------------------------------------------------------ #
    @property
    def vertex_count(self) -> int:
        """Number of vertices (stations) in the graph."""
        return len(self._adjacency)

    @property
    def edge_count(self) -> int:
        """Number of undirected edges (connections) in the graph."""
        return self._edge_count

    # ------------------------------------------------------------------ #
    # Vertex management
    # ------------------------------------------------------------------ #
    def add_vertex(self, vertex: str) -> None:
        """Add a vertex if it does not already exist."""
        self._adjacency.setdefault(vertex, [])

    def has_vertex(self, vertex: str) -> bool:
        """Return True if ``vertex`` is part of the graph."""
        return vertex in self._adjacency

    def vertices(self) -> List[str]:
        """Return all vertex identifiers."""
        return list(self._adjacency)

    def set_station_lines(self, station_name: str, lines: List[str]) -> None:
        """Record the lines serving a station (keyed by station name)."""
        self.station_lines[station_name] = [str(line) for line in lines]

    # ------------------------------------------------------------------ #
    # Edge management
    # ------------------------------------------------------------------ #
    def add_edge(self, edge: Edge) -> None:
        """Add an undirected edge; both endpoints are created if necessary.

        Raises:
            ValueError: If the edge is a self-loop.
        """
        if edge.source == edge.dest:
            raise ValueError("Self-loop edges are not allowed in the subway graph")
        self.add_vertex(edge.source)
        self.add_vertex(edge.dest)
        self._adjacency[edge.source].append(edge)
        self._adjacency[edge.dest].append(edge)
        self._edge_count += 1

    def adj(self, vertex: str) -> List[Edge]:
        """Return the list of edges incident to ``vertex``."""
        return self._adjacency.get(vertex, [])

    def edges(self) -> List[Edge]:
        """Return every distinct edge exactly once."""
        seen = set()
        result: List[Edge] = []
        for incident in self._adjacency.values():
            for edge in incident:
                if id(edge) not in seen:
                    seen.add(id(edge))
                    result.append(edge)
        return result

    def get_edge(self, a: str, b: str) -> Optional[Edge]:
        """Return the first edge joining ``a`` and ``b``, or None."""
        for edge in self.adj(a):
            if edge.other(a) == b:
                return edge
        return None

    def __repr__(self) -> str:
        return f"Graph(vertices={self.vertex_count}, edges={self.edge_count})"


@dataclass
class FareRule:
    """One tier of the Beijing Subway fare table.

    Attributes:
        min_distance_km: Lower bound of the tier (km).
        max_distance_km: Upper bound of the tier (km, inclusive).
        fare_yuan: Fare charged within this tier (yuan).
        extension_km_per_yuan: For the last tier, every this many km beyond
            ``max_distance_km`` adds one yuan. 0 means no extension.
    """

    min_distance_km: float
    max_distance_km: float
    fare_yuan: int
    extension_km_per_yuan: int = 0


@dataclass
class Fare:
    """Computed fare for a route."""

    amount_yuan: int
    distance_km: float


@dataclass
class Query:
    """A user query for a route."""

    start_station: str
    end_station: str
    mode: str
    timestamp: datetime


@dataclass
class RouteSegment:
    """A maximal run of consecutive stations travelled on one line."""

    start_station: str
    end_station: str
    line: str
    distance_m: float
    stations: List[str] = field(default_factory=list)


@dataclass
class TransferInfo:
    """A transfer between two lines at a station."""

    station: str
    from_line: str
    to_line: str


@dataclass
class Route:
    """The complete result of a route query."""

    query: Query
    stations: List[str]
    segments: List[RouteSegment]
    total_distance_m: float
    transfer_count: int
    transfers: List[TransferInfo]
    involved_lines: List[str]
    fare: Fare
    estimated_time_min: float


@dataclass
class PathSummary:
    """Key figures extracted from a route."""

    total_distance_km: float
    total_fare_yuan: int
    transfer_count: int
    estimated_time_minutes: float


@dataclass
class Report:
    """A rendered route report."""

    format: str
    content: str
    output_file: Optional[str] = None


@dataclass
class IntegrityReport:
    """Result of a data integrity check."""

    passed: bool
    errors: List[str]
    checked_at: datetime
