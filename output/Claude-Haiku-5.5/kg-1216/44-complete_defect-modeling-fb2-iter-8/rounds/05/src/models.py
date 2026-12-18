"""Domain models: graph elements (Edge, Graph) and result records (Transfer, LineSegment, Path, Query)."""

from dataclasses import dataclass, field
from typing import Dict, List, Optional


class Edge:
    """Undirected weighted connection between two stations.

    source and dest are station numbers assigned by the caller.
    weight equals the distance in meters; line is the subway line the connection belongs to.
    """

    __slots__ = ("source", "dest", "distance", "weight", "line")

    def __init__(self, source: int, dest: int, distance: float, line: str) -> None:
        if distance < 0:
            raise ValueError(f"edge distance must be non-negative, got {distance}")
        self.source = source
        self.dest = dest
        self.distance = distance
        self.weight = float(distance)
        self.line = line

    def set_distance(self, distance: float) -> None:
        """Update the distance (and therefore the weight) of this connection."""
        if distance < 0:
            raise ValueError(f"edge distance must be non-negative, got {distance}")
        self.distance = distance
        self.weight = float(distance)

    def other(self, node: int) -> int:
        """Return the endpoint opposite to the given station number."""
        if node == self.source:
            return self.dest
        if node == self.dest:
            return self.source
        raise ValueError(f"station {node} is not an endpoint of this edge")

    def __repr__(self) -> str:
        return f"Edge({self.source}, {self.dest}, {self.distance}, {self.line!r})"


class Graph:
    """Weighted undirected graph of subway stations.

    Station numbers are assigned by the caller. The graph can be built directly with
    set_station_lines() and add_edge(); register_station() is an optional helper that
    also records the name <-> number mapping.
    Adjacency lists map each station number to the Edge objects incident to it.
    A station shared by several lines is a single vertex, so interchange stations
    are naturally handled by the path search.
    """

    def __init__(self) -> None:
        self.station_to_number: Dict[str, int] = {}
        self.number_to_station: Dict[int, str] = {}
        self.station_lines: Dict[str, List[str]] = {}
        self.adjacency_list: Dict[int, List[Edge]] = {}
        self._edges: List[Edge] = []

    @property
    def vertex_count(self) -> int:
        """Number of vertices (station numbers) known to the graph."""
        return len(set(self.adjacency_list) | set(self.number_to_station))

    def register_station(self, name: str, number: int) -> None:
        """Optionally register a station name with its (caller-assigned) number."""
        if name in self.station_to_number and self.station_to_number[name] != number:
            raise ValueError(f"station '{name}' is already registered")
        if number in self.number_to_station and self.number_to_station[number] != name:
            raise ValueError(f"station number {number} is already in use")
        self.station_to_number[name] = number
        self.number_to_station[number] = name
        self.adjacency_list.setdefault(number, [])
        self.station_lines.setdefault(name, [])

    def set_station_lines(self, station_name: str, lines: List[str]) -> None:
        """Record the subway lines serving a station."""
        self.station_lines[station_name] = list(lines)

    def add_edge(self, edge: Edge) -> None:
        """Add an undirected edge. Endpoint station numbers are created on demand."""
        self.adjacency_list.setdefault(edge.source, [])
        self.adjacency_list.setdefault(edge.dest, [])
        self.adjacency_list[edge.source].append(edge)
        if edge.dest != edge.source:
            self.adjacency_list[edge.dest].append(edge)
        self._edges.append(edge)

    def neighbors(self, number: int) -> List[Edge]:
        """Return the edges incident to the station number."""
        return self.adjacency_list.get(number, [])

    def station_number(self, name: str) -> int:
        """Return the number of a station name."""
        if name not in self.station_to_number:
            raise KeyError(f"unknown station '{name}'")
        return self.station_to_number[name]

    def station_name(self, number: int) -> str:
        """Return the name of a station number."""
        if number in self.number_to_station:
            return self.number_to_station[number]
        raise KeyError(f"unknown station number {number}")

    def has_station(self, name: str) -> bool:
        """Return True if the station name is registered."""
        return name in self.station_to_number

    def station_names(self) -> List[str]:
        """Return all registered station names, sorted alphabetically."""
        return sorted(self.station_to_number)

    def edges(self) -> List[Edge]:
        """Return all unique edges of the graph."""
        return list(self._edges)

    def lines(self) -> List[str]:
        """Return all subway line names present in the graph, sorted."""
        return sorted({edge.line for edge in self._edges})


@dataclass
class Transfer:
    """A transfer (line change) occurring at a station."""
    transfer_station_name: str
    from_line: str
    to_line: str
    station_lines: List[str] = field(default_factory=list)


@dataclass
class LineSegment:
    """A contiguous stretch of a route travelled on one line."""
    line: str
    start_station: str
    end_station: str
    station_count: int


@dataclass
class Path:
    """A computed route with its key metrics."""
    stations: List[str]
    total_distance_meters: float
    transfer_count: int
    estimated_time_minutes: float
    transfers: List[Transfer] = field(default_factory=list)
    lines: List[str] = field(default_factory=list)
    segments: List[LineSegment] = field(default_factory=list)


@dataclass
class Query:
    """A user query: start/end stations and the options used for it."""
    start_station: str
    end_station: str
    mode: str
    max_transfers: Optional[int] = None
    line_preference: Optional[str] = None
