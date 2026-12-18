"""Core domain models: graph structures and route/result records."""

from dataclasses import dataclass, field
from datetime import datetime
from typing import Dict, Iterator, List, Optional


@dataclass(frozen=True)
class Edge:
    """A directed, weighted connection between two stations.

    Attributes:
        source: Station number of the origin station.
        dest: Station number of the destination station.
        distance: Actual distance in meters (used as the edge weight).
        line: Name of the subway line operating this connection.
    """

    source: str
    dest: str
    distance: float
    line: str

    @property
    def weight(self) -> float:
        """Edge weight used by path algorithms (equal to the distance)."""
        return self.distance


class Graph:
    """Weighted directed graph with adjacency lists.

    Station numbers are assigned by the caller (see ``DataRepository``); the
    graph only stores them as opaque vertex keys. Station-to-line information
    is kept in ``station_lines`` keyed by station name.
    """

    def __init__(self) -> None:
        self._adjacency: Dict[str, List[Edge]] = {}
        self._edge_count: int = 0
        self.station_lines: Dict[str, List[str]] = {}

    @property
    def is_directed(self) -> bool:
        """Edges are directed: each connection is usable only in its listed direction."""
        return True

    @property
    def vertex_count(self) -> int:
        """Number of stations (vertices) in the graph."""
        return len(self._adjacency)

    @property
    def edge_count(self) -> int:
        """Number of directed connections (edges) in the graph."""
        return self._edge_count

    def has_vertex(self, node: str) -> bool:
        """Return True if the station number exists in the graph."""
        return node in self._adjacency

    def add_vertex(self, node: str) -> None:
        """Ensure the station number exists as a vertex."""
        self._adjacency.setdefault(node, [])

    def add_edge(self, edge: Edge) -> None:
        """Add a directed edge, creating its endpoints if necessary.

        Raises:
            TypeError: If ``edge`` is not an ``Edge``.
            ValueError: If the edge distance is negative.
        """
        if not isinstance(edge, Edge):
            raise TypeError("add_edge expects an Edge instance")
        if edge.distance < 0:
            raise ValueError("Edge distance must not be negative")
        self.add_vertex(edge.source)
        self.add_vertex(edge.dest)
        self._adjacency[edge.source].append(edge)
        self._edge_count += 1

    def adjacent(self, node: str) -> List[Edge]:
        """Return the outgoing edges of a station (do not mutate the result)."""
        return self._adjacency.get(node, [])

    def vertices(self) -> List[str]:
        """Return all station numbers in the graph."""
        return list(self._adjacency.keys())

    def edges(self) -> Iterator[Edge]:
        """Iterate over every directed edge in the graph."""
        for edge_list in self._adjacency.values():
            for edge in edge_list:
                yield edge

    def set_station_lines(self, station_name: str, lines: List[str]) -> None:
        """Record the lines serving a station (keyed by station name)."""
        self.station_lines[station_name] = list(lines)

    def lines_of(self, station_name: str) -> List[str]:
        """Return a copy of the line names serving a station."""
        return list(self.station_lines.get(station_name, []))


@dataclass
class RouteSegment:
    """A contiguous ride on a single line.

    Attributes:
        line: Line name.
        from_station: First station of the ride (travel order).
        to_station: Last station of the ride (travel order).
        distance_m: Total distance of the ride in meters.
        station_names: All station names along the ride in travel order.
    """

    line: str
    from_station: str
    to_station: str
    distance_m: float
    station_names: List[str] = field(default_factory=list)

    @property
    def stop_count(self) -> int:
        """Number of hops (inter-station rides) in this segment."""
        return max(len(self.station_names) - 1, 0)


@dataclass
class Transfer:
    """A change of line at a station."""

    station_name: str
    from_line: str
    to_line: str
    transfer_time_minutes: float = 5.0


@dataclass
class RouteResult:
    """The complete answer to a single route query."""

    start_station: str
    end_station: str
    mode: str
    max_transfers: Optional[int]
    preferred_lines: List[str]
    station_sequence: List[str]
    segments: List[RouteSegment]
    transfers: List[Transfer]
    lines: List[str]
    total_distance_m: float
    transfer_count: int
    fare_yuan: int
    estimated_time_minutes: float
    notes: List[str] = field(default_factory=list)
    timestamp: datetime = field(default_factory=datetime.now)
