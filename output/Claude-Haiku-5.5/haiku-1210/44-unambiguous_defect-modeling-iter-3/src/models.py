"""Core domain models: graph primitives and query/path result records."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Set


class Edge:
    """A weighted, undirected connection between two stations.

    ``source`` and ``dest`` are station numbers assigned by the caller.
    ``distance`` (meters) is used as the edge weight.
    """

    __slots__ = ("source", "dest", "distance", "line")

    def __init__(self, source: int, dest: int, distance: float, line: str) -> None:
        if source == dest:
            raise ValueError(f"self-loop edges are not allowed (station {source})")
        if isinstance(distance, bool) or not isinstance(distance, (int, float)):
            raise ValueError("edge distance must be a number")
        if distance < 0:
            raise ValueError("edge distance cannot be negative")
        self.source = source
        self.dest = dest
        self.distance = distance
        self.line = line

    @property
    def weight(self) -> float:
        """Edge weight used by path algorithms (equal to the distance in meters)."""
        return self.distance

    def other(self, vertex: int) -> int:
        """Return the endpoint of this edge opposite to ``vertex``."""
        if vertex == self.source:
            return self.dest
        if vertex == self.dest:
            return self.source
        raise ValueError(f"vertex {vertex} is not an endpoint of {self!r}")

    def __repr__(self) -> str:
        return f"Edge({self.source}, {self.dest}, {self.distance}, {self.line!r})"


class Graph:
    """Weighted undirected graph whose vertices are station numbers.

    Station numbers are assigned by the caller. The graph also keeps the
    declared line membership of each station name for reference.
    """

    def __init__(self) -> None:
        self._adjacency: Dict[int, List[Edge]] = {}
        self._node_lines: Dict[int, Set[str]] = {}
        self._edges: List[Edge] = []
        self.station_lines: Dict[str, List[str]] = {}

    # ----- vertex management -------------------------------------------------
    def add_vertex(self, vertex: int) -> None:
        """Add a vertex (station number) if it is not already present."""
        self._adjacency.setdefault(vertex, [])
        self._node_lines.setdefault(vertex, set())

    def has_vertex(self, vertex: int) -> bool:
        """Return True if the vertex exists in the graph."""
        return vertex in self._adjacency

    def vertices(self) -> List[int]:
        """Return all vertex numbers."""
        return list(self._adjacency)

    def set_station_lines(self, station_name: str, lines: List[str]) -> None:
        """Record the declared lines of a station (keyed by station name)."""
        self.station_lines[station_name] = list(dict.fromkeys(lines))

    # ----- edge management ---------------------------------------------------
    def add_edge(self, edge: Edge) -> None:
        """Add an undirected edge; it is visible from both endpoints."""
        self.add_vertex(edge.source)
        self.add_vertex(edge.dest)
        self._adjacency[edge.source].append(edge)
        self._adjacency[edge.dest].append(edge)
        self._node_lines[edge.source].add(edge.line)
        self._node_lines[edge.dest].add(edge.line)
        self._edges.append(edge)

    def adjacent(self, vertex: int) -> List[Edge]:
        """Return the edges incident to ``vertex``."""
        return self._adjacency.get(vertex, [])

    def edges(self) -> List[Edge]:
        """Return every undirected edge exactly once."""
        return list(self._edges)

    def find_edges(self, u: int, v: int) -> List[Edge]:
        """Return all edges joining ``u`` and ``v``."""
        return [edge for edge in self.adjacent(u) if edge.other(u) == v]

    def lines_at(self, vertex: int) -> List[str]:
        """Return the sorted line names of edges incident to ``vertex``."""
        return sorted(self._node_lines.get(vertex, set()))

    @property
    def vertex_count(self) -> int:
        """Number of vertices in the graph."""
        return len(self._adjacency)

    @property
    def edge_count(self) -> int:
        """Number of undirected edges in the graph."""
        return len(self._edges)


@dataclass
class Station:
    """A subway station with its identifier and the lines serving it."""

    name: str
    station_id: str
    lines: List[str] = field(default_factory=list)

    @property
    def is_transfer_station(self) -> bool:
        """True when more than one line serves the station."""
        return len(set(self.lines)) > 1


@dataclass
class Line:
    """A subway line with its ordered station sequence."""

    name: str
    line_id: str
    station_sequence: List[str] = field(default_factory=list)


@dataclass
class Query:
    """A passenger route query."""

    start_station: str
    end_station: str
    mode: str = "shortest_distance"
    max_transfers: Optional[int] = None
    line_preference: Optional[str] = None


@dataclass
class Path:
    """The result of a route query, ready for reporting."""

    station_sequence: List[str]
    total_distance_meters: float
    total_distance_km: float
    fare: int
    transfer_count: int
    estimated_time_minutes: float
    involved_lines: List[str]
    transfer_points: List[Dict[str, str]] = field(default_factory=list)
    segments: List[Dict[str, object]] = field(default_factory=list)
