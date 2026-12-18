"""
Core domain models for the Beijing Subway fare calculation system.

Contains the weighted directed graph structures used by the path finder as
well as lightweight dataclasses describing routes, fares, queries and reports.
"""

from __future__ import annotations

import sys
from dataclasses import dataclass, field
from datetime import datetime
from typing import Dict, Hashable, Iterator, List, Optional


class Edge:
    """
    A directed, weighted connection between two stations.

    Attributes:
        source: Station number of the origin.
        dest: Station number of the destination.
        weight: Actual inter-station distance in meters (float).
        line: Name of the subway line operating this connection.
    """

    __slots__ = ("source", "dest", "weight", "line")

    def __init__(self, source: Hashable, dest: Hashable, distance: float, line: str):
        self.source = source
        self.dest = dest
        self.weight = float(distance)
        self.line = line

    @property
    def distance(self) -> float:
        """Alias of ``weight`` (distance in meters)."""
        return self.weight

    def __repr__(self) -> str:
        return f"Edge({self.source!r} -> {self.dest!r}, {self.weight:.0f} m, {self.line!r})"


class Graph:
    """
    Weighted directed graph stored as an adjacency list.

    Station numbers (node identifiers) are assigned by the caller. Each
    connection is only usable in the direction in which it was added.
    """

    def __init__(self) -> None:
        self._adjacency: Dict[Hashable, List[Edge]] = {}
        self._edge_count = 0
        # Mapping: station name -> list of line names serving that station.
        self.station_lines: Dict[str, List[str]] = {}

    def add_node(self, node: Hashable) -> None:
        """Ensure ``node`` exists in the graph."""
        self._adjacency.setdefault(node, [])

    def has_node(self, node: Hashable) -> bool:
        """Return True if ``node`` is part of the graph."""
        return node in self._adjacency

    def set_station_lines(self, station_name: str, lines: List[str]) -> None:
        """Record the lines serving a station (keyed by station name)."""
        self.station_lines[station_name] = list(lines)

    def add_edge(self, edge: Edge) -> None:
        """Add a directed edge, creating its endpoints if necessary."""
        if not isinstance(edge, Edge):
            raise TypeError("add_edge expects an Edge instance")
        self.add_node(edge.source)
        self.add_node(edge.dest)
        self._adjacency[edge.source].append(edge)
        self._edge_count += 1

    def adjacent(self, node: Hashable) -> List[Edge]:
        """Return the outgoing edges of ``node`` (empty list if unknown)."""
        return self._adjacency.get(node, [])

    def nodes(self) -> List[Hashable]:
        """Return all node identifiers."""
        return list(self._adjacency.keys())

    def edges(self) -> Iterator[Edge]:
        """Iterate over all edges in the graph."""
        for edge_list in self._adjacency.values():
            yield from edge_list

    @property
    def node_count(self) -> int:
        """Number of nodes (stations)."""
        return len(self._adjacency)

    @property
    def edge_count(self) -> int:
        """Number of directed edges (connections)."""
        return self._edge_count

    def estimate_memory_mb(self) -> float:
        """Rough estimate of the memory held by the graph structure, in MB."""
        total = sys.getsizeof(self._adjacency)
        for node, edge_list in self._adjacency.items():
            total += sys.getsizeof(node) + sys.getsizeof(edge_list)
            for edge in edge_list:
                total += sys.getsizeof(edge)
        return total / (1024.0 * 1024.0)


@dataclass
class Station:
    """A subway station."""

    name: str
    station_number: int
    is_transfer_station: bool = False
    lines: List[str] = field(default_factory=list)


@dataclass
class Line:
    """A subway line."""

    name: str
    code: str


@dataclass
class Transfer:
    """A change of line at a station."""

    station: str
    lines: List[str]
    transfer_time_minutes: float = 5.0
    distance_meters: float = 0.0


@dataclass
class Segment:
    """A maximal run of consecutive stations travelled on one line."""

    line: str
    start_station: str
    end_station: str
    distance_meters: float
    stop_count: int


@dataclass
class Route:
    """Summary of a computed route."""

    stations: List[str]
    segments: List[Segment]
    transfers: List[Transfer]
    total_distance_meters: float
    transfer_count: int
    estimated_time_minutes: float
    fare_yuan: int
    mode: str
    involved_lines: List[str]


@dataclass
class Query:
    """A passenger query."""

    start_station_name: str
    end_station_name: str
    timestamp: datetime = field(default_factory=datetime.now)


@dataclass
class CommandLineOptions:
    """Parsed command-line options."""

    output_file: Optional[str] = None
    format: str = "text"
    mode: str = "shortest_distance"
    max_transfers: Optional[int] = None
    line_preference: Optional[str] = None
    check_data: bool = False


@dataclass
class Fare:
    """A computed fare."""

    amount_yuan: int
    distance_kilometers: float


@dataclass
class FareTier:
    """A distance band of the fare structure."""

    min_distance_km: float
    max_distance_km: float
    price: int
    extension_step_km: float = 0.0


@dataclass
class PathReport:
    """A rendered report and, optionally, where it was written."""

    format: str
    content: str
    output_file_path: Optional[str] = None


@dataclass
class DataIntegrityReport:
    """Result of a data integrity check."""

    passed: bool
    issues: List[str] = field(default_factory=list)
