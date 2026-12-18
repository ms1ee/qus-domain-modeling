"""Domain models, the weighted undirected graph, and custom exceptions.

Station numbers (integers) are assigned by the caller (see ``DataManager``);
``Graph`` only stores adjacency information keyed by those numbers.
"""

import sys
from dataclasses import dataclass, field
from typing import Dict, Iterator, List, Optional


# ---------------------------------------------------------------------------
# Exceptions
# ---------------------------------------------------------------------------

class SubwayError(Exception):
    """Base class for all errors raised by the subway system."""


class DataError(SubwayError):
    """Raised when the subway dataset cannot be loaded or is malformed."""


class InputValidationError(SubwayError):
    """Raised when user input or a parameter fails validation."""


class PathNotFoundError(SubwayError):
    """Raised when no route satisfies the query constraints."""


class FareCalculationError(SubwayError):
    """Raised when a fare cannot be calculated for the given distance."""


# ---------------------------------------------------------------------------
# Network entities
# ---------------------------------------------------------------------------

@dataclass
class Station:
    """A subway station."""

    stationId: int
    name: str
    isTransfer: bool = False


@dataclass
class Line:
    """A subway line."""

    lineId: str
    name: str


class Edge:
    """A directed view of a connection between two stations.

    Each physical connection is stored as two ``Edge`` objects (one per
    direction) that reference each other through ``twin``. This lets the
    shortest-path algorithm simply iterate ``Graph.neighbors(node)`` and use
    ``edge.dest``.

    Attributes:
        source: Station number where the edge starts.
        dest: Station number where the edge ends.
        distance: Physical distance in meters.
        line: Name of the subway line the connection belongs to.
        twin: The opposite-direction edge (or None if not yet attached).
    """

    __slots__ = ("source", "dest", "distance", "line", "twin")

    def __init__(self, source: int, dest: int, distance: float, line: str) -> None:
        self.source = source
        self.dest = dest
        self.distance = float(distance)
        self.line = line
        self.twin: Optional["Edge"] = None

    @property
    def weight(self) -> float:
        """Edge weight used by shortest-path algorithms (equals distance in meters)."""
        return self.distance

    def reversed(self) -> "Edge":
        """Return a new edge running in the opposite direction."""
        return Edge(self.dest, self.source, self.distance, self.line)

    def __repr__(self) -> str:
        return (
            f"Edge(source={self.source}, dest={self.dest}, "
            f"distance={self.distance}, line={self.line!r})"
        )


class Graph:
    """Weighted undirected graph implemented with adjacency lists.

    Station numbers are assigned by the caller. ``station_lines`` maps official
    station names to the list of lines serving that station, which is used to
    identify transfer stations.
    """

    def __init__(self) -> None:
        self._adj: Dict[int, List[Edge]] = {}
        self._edge_count: int = 0
        self.station_lines: Dict[str, List[str]] = {}

    # -- size information --------------------------------------------------

    @property
    def node_count(self) -> int:
        """Number of stations (nodes) in the graph."""
        return len(self._adj)

    @property
    def edge_count(self) -> int:
        """Number of undirected connections (edges) in the graph."""
        return self._edge_count

    def memory_usage_mb(self) -> float:
        """Estimate the memory used by the adjacency structure, in megabytes."""
        total = sys.getsizeof(self._adj)
        for node, edges in self._adj.items():
            total += sys.getsizeof(node) + sys.getsizeof(edges)
            for edge in edges:
                total += sys.getsizeof(edge) + sys.getsizeof(edge.distance)
        return round(total / (1024 * 1024), 4)

    # -- node management ---------------------------------------------------

    def add_node(self, node: int) -> None:
        """Add a node if it does not already exist."""
        self._adj.setdefault(node, [])

    def has_node(self, node: int) -> bool:
        """Return True if the node exists in the graph."""
        return node in self._adj

    def nodes(self) -> List[int]:
        """Return all node numbers."""
        return list(self._adj.keys())

    def set_station_lines(self, station_name: str, lines: List[str]) -> None:
        """Record the lines serving a station (replaces any previous value)."""
        self.station_lines[station_name] = list(lines)

    # -- edge management ---------------------------------------------------

    def add_edge(self, edge: Edge) -> None:
        """Add an undirected connection between two stations.

        Both directions are stored so that adjacency lookups are O(1) per edge.

        Raises:
            ValueError: If the edge is a self-loop or has a non-positive distance.
        """
        if edge.source == edge.dest:
            raise ValueError("Self-loop edges are not allowed")
        if edge.distance <= 0:
            raise ValueError("Edge distance must be positive")
        self.add_node(edge.source)
        self.add_node(edge.dest)
        forward = edge
        backward = edge.reversed()
        forward.twin = backward
        backward.twin = forward
        self._adj[edge.source].append(forward)
        self._adj[edge.dest].append(backward)
        self._edge_count += 1

    def neighbors(self, node: int) -> List[Edge]:
        """Return the directed edges leaving ``node``."""
        return self._adj.get(node, [])

    def get_edges_between(self, a: int, b: int) -> List[Edge]:
        """Return the directed edges from ``a`` to ``b``."""
        return [edge for edge in self._adj.get(a, []) if edge.dest == b]

    def undirected_edges(self) -> Iterator[Edge]:
        """Yield each undirected connection exactly once (in its stored direction)."""
        for edges in self._adj.values():
            for edge in edges:
                if edge.source < edge.dest:
                    yield edge

    def update_edge_distance(
        self, a: int, b: int, distance: float, line: Optional[str] = None
    ) -> int:
        """Update the distance of connections between two stations.

        Args:
            a: First station number.
            b: Second station number.
            distance: New distance in meters (must be positive).
            line: Optional line filter; if None all connections are updated.

        Returns:
            Number of connections updated (0 if none matched).
        """
        if distance <= 0:
            raise ValueError("Distance must be positive")
        updated = 0
        new_value = float(distance)
        for edge in self._adj.get(a, []):
            if edge.dest == b and (line is None or edge.line == line):
                edge.distance = new_value
                if edge.twin is not None:
                    edge.twin.distance = new_value
                updated += 1
        return updated


# ---------------------------------------------------------------------------
# Query and path results
# ---------------------------------------------------------------------------

@dataclass
class Query:
    """A user's route query."""

    startStation: str
    endStation: str
    mode: str = "shortest_distance"
    maxTransfers: Optional[int] = None
    linePreference: Optional[str] = None


@dataclass
class PathSegment:
    """A maximal run of consecutive stations travelled on the same line."""

    order: int
    line: str
    startStation: str
    endStation: str
    distanceMeters: float = 0.0
    hopCount: int = 0


@dataclass
class TransferInfo:
    """A transfer point where the rider changes from one line to another."""

    stationName: str
    fromLine: str
    toLine: str
    stationLines: List[str] = field(default_factory=list)


@dataclass
class Path:
    """The computed route and its derived metrics."""

    stations: List[str]
    segments: List[PathSegment]
    transfers: List[TransferInfo]
    totalDistanceMeters: float
    totalFare: int
    transferCount: int
    estimatedTimeMinutes: float
    lines: List[str]

    @property
    def totalDistanceKm(self) -> float:
        """Total distance in kilometers, rounded to 3 decimals."""
        return round(self.totalDistanceMeters / 1000.0, 3)
