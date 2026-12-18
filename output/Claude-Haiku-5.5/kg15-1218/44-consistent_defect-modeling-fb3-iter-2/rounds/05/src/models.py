"""Core data models used across the subway fare system.

Graph and edge structures are defined here; higher-level result objects
(routes, summaries, queries, fares) are simple dataclasses.
"""
from __future__ import annotations

import sys
from dataclasses import dataclass, field
from typing import Iterator, Optional


class _CallableWeight(float):
    """A float edge weight that can also be called, returning its own value.

    This lets ``edge.weight`` behave as an attribute while ``edge.weight()``
    also works for callers that treat it as a method.
    """

    def __call__(self) -> float:
        return float(self)


class Edge:
    """A directed, weighted connection between two station numbers.

    Attributes:
        source: Station number of the origin.
        dest: Station number of the destination.
        distance: Actual distance in meters.
        line: Name of the subway line operating this connection.
        weight: Edge weight used by path algorithms (equal to the distance in meters).
    """

    __slots__ = ("source", "dest", "distance", "line")

    def __init__(self, source: int, dest: int, distance: float, line: str) -> None:
        if distance < 0:
            raise ValueError("Edge distance cannot be negative")
        self.source = source
        self.dest = dest
        self.distance = float(distance)
        self.line = str(line)

    @property
    def weight(self) -> _CallableWeight:
        """Edge weight used by path algorithms (equal to the distance in meters)."""
        return _CallableWeight(self.distance)

    def __repr__(self) -> str:
        return f"Edge({self.source}->{self.dest}, {self.distance}m, line={self.line!r})"


class Graph:
    """Weighted directed graph stored as adjacency lists.

    Station numbers are assigned by the caller; the graph only stores them.
    Each connection is usable only in its listed direction.
    """

    def __init__(self) -> None:
        self._adj: dict[int, list[Edge]] = {}
        self._edge_count = 0
        # Station name -> list of lines serving that station.
        self.station_lines: dict[str, list[str]] = {}

    # ----- size information -------------------------------------------------
    @property
    def node_count(self) -> int:
        """Number of stations (nodes) in the graph."""
        return len(self._adj)

    @property
    def edge_count(self) -> int:
        """Number of directed edges in the graph."""
        return self._edge_count

    # ----- mutation ---------------------------------------------------------
    def add_node(self, node: int) -> None:
        """Ensure a node exists in the graph."""
        self._adj.setdefault(node, [])

    def has_node(self, node: int) -> bool:
        """Return True if the node exists."""
        return node in self._adj

    def set_station_lines(self, station_name: str, lines: list[str]) -> None:
        """Set the lines serving a station (duplicates removed, order kept)."""
        self.station_lines[station_name] = list(dict.fromkeys(lines))

    def add_edge(self, edge: Edge) -> None:
        """Add a directed edge, creating its endpoint nodes if necessary."""
        self.add_node(edge.source)
        self.add_node(edge.dest)
        self._adj[edge.source].append(edge)
        self._edge_count += 1

    # ----- queries ----------------------------------------------------------
    def adjacent(self, node: int) -> list[Edge]:
        """Return the outgoing edges of a node (empty list if unknown)."""
        return self._adj.get(node, [])

    def nodes(self) -> list[int]:
        """Return all node numbers."""
        return list(self._adj.keys())

    def edges(self) -> Iterator[Edge]:
        """Iterate over all directed edges."""
        for edges in self._adj.values():
            yield from edges

    def find_edges(self, source: int, dest: int) -> list[Edge]:
        """Return all edges from ``source`` to ``dest``."""
        return [edge for edge in self.adjacent(source) if edge.dest == dest]

    def memory_usage_mb(self) -> float:
        """Estimate the memory used by the adjacency structure in megabytes."""
        total = sys.getsizeof(self._adj)
        for node, edges in self._adj.items():
            total += sys.getsizeof(node) + sys.getsizeof(edges)
        for edge in self.edges():
            total += sys.getsizeof(edge)
        return total / (1024 * 1024)


@dataclass
class Transfer:
    """A change of subway line at a station."""

    station_name: str
    from_line: str
    to_line: str


@dataclass
class Route:
    """A computed journey through the network.

    ``station_sequence`` is listed in travel order (start to end).
    ``segments`` holds ``(line, start_station, end_station)`` tuples.
    """

    station_sequence: list[str]
    total_distance_m: float
    transfer_count: int
    involved_lines: list[str]
    transfers: list[Transfer] = field(default_factory=list)
    segments: list[tuple[str, str, str]] = field(default_factory=list)


@dataclass
class Query:
    """A user query and its options."""

    start_station: str
    end_station: str
    mode: str
    max_transfers: Optional[int]
    line_preference: Optional[str]
    output_format: str
    output_file: Optional[str]


@dataclass
class PathSummary:
    """Key figures extracted from a route."""

    total_distance_m: float
    total_fare_yuan: int
    transfer_count: int
    estimated_time_minutes: float


@dataclass
class Fare:
    """A fare amount together with the distance it was computed for."""

    amount_yuan: int
    distance_m: float


@dataclass
class FareRule:
    """A distance band of the fare structure."""

    min_distance_m: float
    max_distance_m: float
    fare_yuan: int
    increment_km_per_yuan: int = 0
