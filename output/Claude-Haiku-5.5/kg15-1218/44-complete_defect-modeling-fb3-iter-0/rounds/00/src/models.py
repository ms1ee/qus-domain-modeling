"""
Core domain models for the Beijing Subway fare system.

Contains the weighted undirected graph used for path finding, as well as
the station, line, transfer, query and route records.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Dict, Iterable, Iterator, List, Optional, Tuple


class Edge:
    """
    A weighted, undirected connection between two station numbers.

    Attributes:
        source: number of the first station.
        dest: number of the second station.
        distance: physical distance in meters (also used as the edge weight).
        line: name of the subway line this connection belongs to.
    """

    __slots__ = ("source", "dest", "distance", "line")

    def __init__(self, source: int, dest: int, distance: float, line: str) -> None:
        if source == dest:
            raise ValueError("Self-loop edges are not allowed")
        if distance < 0:
            raise ValueError(f"Edge distance must be non-negative, got {distance}")
        self.source = source
        self.dest = dest
        self.distance = distance
        self.line = line

    @property
    def weight(self) -> float:
        """Edge weight used by shortest path algorithms (equal to the distance)."""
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
    """
    Weighted undirected graph represented with adjacency lists.

    Vertices are station numbers (integers assigned by the caller).
    ``station_lines`` maps station names to the lines serving them.
    """

    def __init__(self) -> None:
        self._adj: Dict[int, List[Edge]] = {}
        self.station_lines: Dict[str, List[str]] = {}

    # ----- vertex management -------------------------------------------------
    def add_vertex(self, vertex: int) -> None:
        """Add a vertex if it is not already present."""
        self._adj.setdefault(vertex, [])

    def has_vertex(self, vertex: int) -> bool:
        """Return True if the vertex exists in the graph."""
        return vertex in self._adj

    def vertices(self) -> List[int]:
        """Return all vertex numbers."""
        return list(self._adj.keys())

    def vertex_count(self) -> int:
        """Return the number of vertices."""
        return len(self._adj)

    def set_station_lines(self, station_name: str, lines: Iterable[str]) -> None:
        """Record the lines that serve a station."""
        self.station_lines[station_name] = list(lines)

    # ----- edge management ---------------------------------------------------
    def add_edge(self, edge: Edge) -> None:
        """Add an undirected edge, registering both endpoints as vertices."""
        self.add_vertex(edge.source)
        self.add_vertex(edge.dest)
        self._adj[edge.source].append(edge)
        self._adj[edge.dest].append(edge)

    def remove_edge(self, edge: Edge) -> None:
        """Remove an edge from both adjacency lists."""
        self._adj[edge.source].remove(edge)
        self._adj[edge.dest].remove(edge)

    def adjacent(self, vertex: int) -> List[Edge]:
        """Return the edges incident to ``vertex`` (treat the result as read-only)."""
        return self._adj.get(vertex, [])

    def get_edges_between(self, u: int, v: int) -> List[Edge]:
        """Return all edges directly connecting ``u`` and ``v``."""
        return [edge for edge in self._adj.get(u, []) if edge.other(u) == v]

    def edges(self) -> Iterator[Edge]:
        """Iterate over every distinct edge exactly once."""
        for vertex, incident in self._adj.items():
            for edge in incident:
                if edge.source == vertex:
                    yield edge

    def edge_count(self) -> int:
        """Return the number of distinct edges."""
        return sum(1 for _ in self.edges())


@dataclass
class Line:
    """A subway line with its ordered station names."""

    name: str
    code: str = ""
    is_main_line: bool = False
    station_names: List[str] = field(default_factory=list)


@dataclass
class Station:
    """A subway station. ``lines`` lists every line serving the station."""

    id: int
    name: str
    lines: List[str] = field(default_factory=list)

    @property
    def is_transfer_station(self) -> bool:
        """A station served by more than one line is a transfer station."""
        return len(self.lines) > 1


@dataclass
class Transfer:
    """A change of line at a station."""

    station_name: str
    from_line: str
    to_line: str


@dataclass
class Query:
    """A passenger query: origin, destination and the settings used."""

    start_station: str
    end_station: str
    mode: str
    max_transfers: Optional[int]
    line_preference: Optional[str]
    timestamp: datetime


def build_segments(names: List[str], edges: List[Edge]) -> List[Tuple[str, List[str]]]:
    """
    Group a path into consecutive line segments.

    Args:
        names: station names along the path (length = len(edges) + 1).
        edges: edges traversed, in order.

    Returns:
        A list of ``(line_name, station_names)`` tuples. Adjacent segments share
        the transfer station as their boundary.
    """
    if not edges:
        return []
    segments: List[Tuple[str, List[str]]] = []
    current_line = edges[0].line
    current: List[str] = [names[0]]
    for index, edge in enumerate(edges):
        if edge.line != current_line:
            segments.append((current_line, current))
            current_line = edge.line
            current = [names[index]]
        current.append(names[index + 1])
    segments.append((current_line, current))
    return segments


def build_transfers(names: List[str], edges: List[Edge]) -> List[Transfer]:
    """Derive the transfer stations (line changes) from a path."""
    segments = build_segments(names, edges)
    transfers: List[Transfer] = []
    for index in range(len(segments) - 1):
        transfers.append(
            Transfer(
                station_name=segments[index][1][-1],
                from_line=segments[index][0],
                to_line=segments[index + 1][0],
            )
        )
    return transfers


def unique_lines(edges: List[Edge]) -> List[str]:
    """Return the distinct line names used by the edges, in order of appearance."""
    seen: List[str] = []
    for edge in edges:
        if edge.line not in seen:
            seen.append(edge.line)
    return seen


@dataclass
class Route:
    """The result of a path query."""

    station_numbers: List[int]
    station_names: List[str]
    edges: List[Edge]
    total_distance: float
    transfer_count: int
    estimated_time: float
    fare: int
    transfers: List[Transfer]
    lines: List[str]

    def segments(self) -> List[Tuple[str, List[str]]]:
        """Return the line segments of this route."""
        return build_segments(self.station_names, self.edges)
