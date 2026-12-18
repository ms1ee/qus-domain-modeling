"""Core data models for the Beijing Subway fare calculation system.

Contains the weighted undirected graph used for network modeling, the edge
type, and the data classes describing routes, transfers and queries.
Station numbers are assigned by the caller; Graph does not invent them.
"""

from dataclasses import dataclass, field
from typing import Optional


class Edge:
    """A weighted, line-labelled connection between two stations.

    ``source`` and ``dest`` are station numbers (not names). ``weight`` is the
    edge weight used by path algorithms and equals the physical distance in
    meters.
    """

    def __init__(self, source: int, dest: int, distance: float, line: str) -> None:
        self.source = source
        self.dest = dest
        self.distance = distance
        self.weight = distance
        self.line = line

    def __repr__(self) -> str:
        return f"Edge({self.source}->{self.dest}, {self.distance}m, {self.line!r})"


class Graph:
    """Weighted undirected graph of subway stations.

    Each undirected connection is stored as two directed edges in the
    adjacency list so that neighbour lookup is O(degree). Nodes are created
    implicitly when an edge references them, and names can optionally be
    mapped to numbers via ``register_station``.
    """

    def __init__(self) -> None:
        # station name -> station number (only for names registered by caller)
        self.station_to_number: dict[str, int] = {}
        # station number -> station name
        self.number_to_station: dict[int, str] = {}
        # station name -> list of line names serving the station
        self.station_lines: dict[str, list[str]] = {}
        # station number -> outgoing edges
        self.adjacency_list: dict[int, list[Edge]] = {}
        self.node_count = 0
        self.edge_count = 0

    def register_station(self, name: str, number: int) -> None:
        """Associate a station name with a caller-assigned number."""
        if not name:
            raise ValueError("Station name must be a non-empty string")
        if name in self.station_to_number:
            raise ValueError(f"Duplicate station name: {name}")
        if number in self.number_to_station:
            raise ValueError(f"Duplicate station number: {number}")
        self.station_to_number[name] = number
        self.number_to_station[number] = name
        self.station_lines.setdefault(name, [])
        self._ensure_node(number)

    def _ensure_node(self, number: int) -> None:
        if number not in self.adjacency_list:
            self.adjacency_list[number] = []
            self.node_count = len(self.adjacency_list)

    def set_station_lines(self, station_name: str, lines: list[str]) -> None:
        """Set the list of lines that serve a station (by name)."""
        self.station_lines[station_name] = list(lines)

    def add_edge(self, edge: Edge) -> None:
        """Add an undirected edge (stored in both directions)."""
        if edge.source == edge.dest:
            raise ValueError("Self-loop edges are not allowed")
        if edge.weight < 0:
            raise ValueError("Edge distance must be non-negative")
        self._ensure_node(edge.source)
        self._ensure_node(edge.dest)
        self.adjacency_list[edge.source].append(edge)
        self.adjacency_list[edge.dest].append(
            Edge(edge.dest, edge.source, edge.distance, edge.line)
        )
        self.edge_count += 1

    def neighbors(self, number: int) -> list[Edge]:
        """Return the outgoing edges of a station number."""
        return self.adjacency_list.get(number, [])

    def has_station(self, name: str) -> bool:
        """Return True if a station with this name is known."""
        return name in self.station_lines or name in self.station_to_number

    def station_number(self, name: str) -> int:
        """Return the number of a station name."""
        try:
            return self.station_to_number[name]
        except KeyError:
            raise KeyError(f"Unknown station: {name}") from None

    def station_name(self, number: int) -> str:
        """Return the name of a station number."""
        return self.number_to_station[number]

    def lines_of(self, name: str) -> list[str]:
        """Return a copy of the lines serving a station name."""
        return list(self.station_lines.get(name, []))

    def station_names(self) -> list[str]:
        """Return all registered station names ordered by station number."""
        return [self.number_to_station[n] for n in sorted(self.number_to_station)]


@dataclass
class Transfer:
    """A transfer point where passengers change between lines."""

    station_name: str
    lines_involved: list[str] = field(default_factory=list)


@dataclass
class LineSegment:
    """A contiguous part of a route travelled on a single line."""

    line: str
    stations: list[str] = field(default_factory=list)


@dataclass
class Route:
    """The result of a path query."""

    station_sequence: list[str]
    total_distance: float
    transfer_count: int
    estimated_time: float
    involved_lines: list[str]
    transfers: list[Transfer] = field(default_factory=list)
    segments: list[LineSegment] = field(default_factory=list)


@dataclass
class PathQuery:
    """A validated user query for a path between two stations."""

    start_station: str
    end_station: str
    mode: str = "shortest_distance"
    max_transfers: Optional[int] = None
    line_preference: Optional[str] = None
