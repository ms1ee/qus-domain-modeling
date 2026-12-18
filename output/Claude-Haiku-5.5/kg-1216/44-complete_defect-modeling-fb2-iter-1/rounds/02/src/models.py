"""Core data structures: weighted undirected graph, edges, queries and routes."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional


@dataclass
class Edge:
    """A weighted connection between two stations.

    Attributes:
        source: Station number of the origin station.
        dest: Station number of the destination station.
        distance: Physical distance between the stations in meters.
        line: Name of the subway line operating this connection.
    """

    source: int
    dest: int
    distance: float
    line: str

    @property
    def weight(self) -> float:
        """Edge weight used by shortest-path search (equal to the distance)."""
        return float(self.distance)


class Graph:
    """Weighted undirected graph stored as adjacency lists.

    Station numbers are assigned by the caller. The graph keeps the adjacency
    lists keyed by station number, and maps station names to the lines that
    serve them in ``station_lines``.
    """

    def __init__(self) -> None:
        self._adjacency: dict[int, list[Edge]] = {}
        self._edges: list[Edge] = []
        # Station name -> list of line names serving the station.
        self.station_lines: dict[str, list[str]] = {}

    def add_node(self, node: int) -> None:
        """Register a station number as a graph node (no-op if present)."""
        self._adjacency.setdefault(node, [])

    def has_node(self, node: int) -> bool:
        """Return True if the station number is a node of the graph."""
        return node in self._adjacency

    def nodes(self) -> list[int]:
        """Return all station numbers in ascending order."""
        return sorted(self._adjacency)

    def node_count(self) -> int:
        """Return the number of nodes."""
        return len(self._adjacency)

    def edge_count(self) -> int:
        """Return the number of undirected edges."""
        return len(self._edges)

    def set_station_lines(self, station_name: str, lines: list[str]) -> None:
        """Record the lines serving a station (duplicates removed, order kept)."""
        self.station_lines[station_name] = list(dict.fromkeys(lines))

    def add_edge(self, edge: Edge) -> None:
        """Add an undirected edge; it is stored in both adjacency lists.

        Raises:
            ValueError: If the edge is a self-loop.
        """
        if edge.source == edge.dest:
            raise ValueError("self-loop edges are not allowed")
        self.add_node(edge.source)
        self.add_node(edge.dest)
        self._adjacency[edge.source].append(edge)
        self._adjacency[edge.dest].append(
            Edge(edge.dest, edge.source, edge.distance, edge.line)
        )
        self._edges.append(edge)

    def adjacent(self, node: int) -> list[Edge]:
        """Return the edges leaving ``node``; each edge has ``source == node``."""
        return self._adjacency.get(node, [])

    def edges(self) -> list[Edge]:
        """Return a copy of the list of undirected edges (each listed once)."""
        return list(self._edges)


@dataclass
class Transfer:
    """A line change at a station during a journey."""

    station_name: str
    from_line: str
    to_line: str


@dataclass
class Query:
    """A user query describing the requested journey and options."""

    start_station: str
    end_station: str
    mode: str
    max_transfers: Optional[int] = None
    line_preference: Optional[str] = None


@dataclass
class Route:
    """The result of a path calculation together with fare and time estimates."""

    start_station: str
    end_station: str
    mode: str
    station_names: list[str] = field(default_factory=list)
    edges: list[Edge] = field(default_factory=list)
    total_distance_meters: float = 0.0
    transfer_count: int = 0
    transfers: list[Transfer] = field(default_factory=list)
    lines: list[str] = field(default_factory=list)
    fare: int = 0
    estimated_time_minutes: float = 0.0
