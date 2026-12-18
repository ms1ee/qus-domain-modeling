"""Core data models: graph structures, queries, routes and segments."""

from dataclasses import dataclass, field
from datetime import datetime
from typing import Dict, List, Optional


class Edge:
    """A weighted, undirected connection between two stations on one line.

    Attributes:
        source: Station number of one endpoint.
        dest: Station number of the other endpoint.
        distance: Physical distance in meters.
        line: Name of the subway line operating this connection.
    """

    def __init__(self, source: int, dest: int, distance: float, line: str) -> None:
        if source == dest:
            raise ValueError("Self-loop edges are not allowed")
        if distance < 0:
            raise ValueError("Edge distance must be non-negative")
        self.source = source
        self.dest = dest
        self.distance = distance
        self.line = line

    @property
    def weight(self) -> float:
        """Edge weight used by path algorithms (equal to the distance in meters)."""
        return self.distance

    def other(self, vertex: int) -> int:
        """Return the endpoint of this edge that is not ``vertex``."""
        if vertex == self.source:
            return self.dest
        if vertex == self.dest:
            return self.source
        raise ValueError(f"Vertex {vertex} is not an endpoint of this edge")

    def __repr__(self) -> str:
        return f"Edge({self.source}, {self.dest}, {self.distance}, {self.line!r})"


class Graph:
    """Weighted undirected graph using adjacency lists.

    Station numbers (vertices) are assigned by the caller. The graph also keeps
    a mapping from station names to the lines serving them, which is used to
    detect transfer stations.
    """

    def __init__(self) -> None:
        self._adj: Dict[int, List[Edge]] = {}
        self._edges: List[Edge] = []
        self.station_lines: Dict[str, List[str]] = {}

    def add_vertex(self, vertex: int) -> None:
        """Ensure ``vertex`` exists in the graph."""
        self._adj.setdefault(vertex, [])

    def has_vertex(self, vertex: int) -> bool:
        """Return True if ``vertex`` is part of the graph."""
        return vertex in self._adj

    def set_station_lines(self, station_name: str, lines: List[str]) -> None:
        """Record the lines serving a station (keyed by station name)."""
        self.station_lines[station_name] = list(lines)

    def is_transfer_station(self, station_name: str) -> bool:
        """Return True if the station is served by more than one line."""
        return len(self.station_lines.get(station_name, [])) > 1

    def add_edge(self, edge: Edge) -> None:
        """Add an undirected edge, creating its endpoints if necessary."""
        self.add_vertex(edge.source)
        self.add_vertex(edge.dest)
        self._adj[edge.source].append(edge)
        self._adj[edge.dest].append(edge)
        self._edges.append(edge)

    def adjacent(self, vertex: int) -> List[Edge]:
        """Return the edges incident to ``vertex`` (do not mutate the result)."""
        return self._adj.get(vertex, [])

    def vertices(self) -> List[int]:
        """Return all vertex numbers in ascending order."""
        return sorted(self._adj)

    def edges(self) -> List[Edge]:
        """Return all edges of the graph."""
        return list(self._edges)

    @property
    def vertex_count(self) -> int:
        """Number of vertices (stations)."""
        return len(self._adj)

    @property
    def edge_count(self) -> int:
        """Number of undirected edges (connections)."""
        return len(self._edges)


@dataclass
class Query:
    """A passenger query issued through the command line."""

    start_station: str
    end_station: str
    mode: str
    max_transfers: Optional[int]
    line_preference: Optional[str]
    timestamp: datetime = field(default_factory=datetime.now)


@dataclass
class RouteSegment:
    """A maximal run of consecutive stations travelled on the same line."""

    line_name: str
    start_station: str
    end_station: str
    distance_m: float


@dataclass
class Route:
    """The result of a path query together with its fare and summary data."""

    station_names: List[str]
    segments: List[RouteSegment]
    total_distance_m: float
    transfer_count: int
    transfer_stations: List[str]
    lines: List[str]
    fare_yuan: int
    estimated_time_min: float

    @property
    def total_distance_km(self) -> float:
        """Total distance in kilometers."""
        return self.total_distance_m / 1000.0
