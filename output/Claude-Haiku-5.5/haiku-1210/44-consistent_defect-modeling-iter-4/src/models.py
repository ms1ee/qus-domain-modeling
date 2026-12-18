"""Core data models: graph, edges, stations, queries, routes and reports."""

from dataclasses import dataclass, field
from typing import Dict, Iterator, List, Optional, Tuple


@dataclass(frozen=True)
class Edge:
    """A directed, weighted connection between two stations.

    ``source`` and ``dest`` are station numbers, ``distance`` is in meters,
    ``line`` is the name of the subway line the connection belongs to.
    The weight used by path algorithms is the distance.
    """

    source: int
    dest: int
    distance: float
    line: str

    @property
    def weight(self) -> float:
        """Edge weight used by shortest-path computations (equal to the distance)."""
        return self.distance


@dataclass(frozen=True)
class Station:
    """Snapshot of a station with its number and the lines serving it."""

    name: str
    number: int
    lines: Tuple[str, ...] = ()

    @property
    def is_transfer_station(self) -> bool:
        """A station served by more than one line is a transfer station."""
        return len(self.lines) > 1


class Graph:
    """Weighted directed graph of subway stations.

    Station numbers are assigned by the caller (see ``network.build_graph``).
    Each connection is usable only in the direction it was added.
    """

    def __init__(self) -> None:
        # station number -> outgoing edges
        self.adjacency: Dict[int, List[Edge]] = {}
        # station name -> list of line names serving the station
        self.station_lines: Dict[str, List[str]] = {}
        # station name <-> station number mappings
        self.station_to_number: Dict[str, int] = {}
        self.number_to_station: Dict[int, str] = {}

    # ----- station management -------------------------------------------------
    def add_station(self, name: str, number: int) -> None:
        """Register a station with the given number. Idempotent for identical pairs."""
        if isinstance(number, bool) or not isinstance(number, int):
            raise TypeError("station number must be an int")
        existing = self.station_to_number.get(name)
        if existing is not None and existing != number:
            raise ValueError(f"station '{name}' already registered with a different number")
        owner = self.number_to_station.get(number)
        if owner is not None and owner != name:
            raise ValueError(f"station number {number} already used by '{owner}'")
        self.station_to_number[name] = number
        self.number_to_station[number] = name
        self.station_lines.setdefault(name, [])
        self.adjacency.setdefault(number, [])

    def set_station_lines(self, station_name: str, lines) -> None:
        """Set the (de-duplicated, order-preserving) lines serving a station."""
        if station_name not in self.station_to_number:
            raise KeyError(f"unknown station '{station_name}'")
        unique: List[str] = []
        for line in lines:
            text = str(line).strip()
            if text and text not in unique:
                unique.append(text)
        self.station_lines[station_name] = unique

    # ----- edge management ----------------------------------------------------
    def add_edge(self, edge: Edge) -> None:
        """Add a directed edge. Both endpoint numbers must already be registered."""
        if edge.source not in self.adjacency or edge.dest not in self.adjacency:
            raise KeyError(f"edge endpoints {edge.source}->{edge.dest} are not registered stations")
        if edge.distance < 0:
            raise ValueError("edge distance must not be negative")
        self.adjacency[edge.source].append(edge)

    # ----- queries ------------------------------------------------------------
    def neighbors(self, number: int) -> List[Edge]:
        """Outgoing edges of station ``number`` (empty list if unknown)."""
        return self.adjacency.get(number, [])

    def has_station(self, name: str) -> bool:
        return name in self.station_to_number

    def has_number(self, number: int) -> bool:
        return number in self.number_to_station

    def number_of(self, name: str) -> int:
        return self.station_to_number[name]

    def name_of(self, number: int) -> str:
        return self.number_to_station[number]

    def get_station(self, number: int) -> Station:
        name = self.number_to_station[number]
        return Station(name=name, number=number, lines=tuple(self.station_lines.get(name, [])))

    def station_names(self) -> List[str]:
        return list(self.station_to_number)

    def edges(self) -> Iterator[Edge]:
        for outgoing in self.adjacency.values():
            yield from outgoing

    def all_lines(self) -> List[str]:
        """Sorted list of every line name known to the graph."""
        lines = set()
        for station_line_list in self.station_lines.values():
            lines.update(station_line_list)
        for edge in self.edges():
            lines.add(edge.line)
        return sorted(lines)

    @property
    def station_count(self) -> int:
        return len(self.number_to_station)

    @property
    def edge_count(self) -> int:
        return sum(len(outgoing) for outgoing in self.adjacency.values())


@dataclass
class Query:
    """A user's path query."""

    start_station: str
    end_station: str
    mode: str = "shortest_distance"
    max_transfers: Optional[int] = None
    line_preference: Optional[str] = None


@dataclass
class TransferDetail:
    """A transfer point and the subway lines involved at that station."""

    station_name: str
    involved_lines: List[str] = field(default_factory=list)


@dataclass
class LineSegment:
    """A maximal run of consecutive stations travelled on one line."""

    line: str
    start_station: str
    end_station: str
    station_count: int
    distance: float


@dataclass
class Route:
    """A computed route with its derived metrics."""

    station_names: List[str]
    station_numbers: List[int]
    edges: List[Edge]
    total_distance: float
    transfer_count: int
    transfers: List[TransferDetail]
    segments: List[LineSegment]
    lines: List[str]
    fare: int
    estimated_time: float


@dataclass
class PathSummary:
    """Key figures extracted from a route."""

    total_distance_m: float
    total_fare: int
    transfer_count: int
    estimated_time_minutes: float


@dataclass
class PathReport:
    """A rendered report in a given format ("text" or "json")."""

    format: str
    content: str
