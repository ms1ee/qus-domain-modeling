"""Domain models: the subway graph, edges, routes, queries and summaries."""

from dataclasses import dataclass
from typing import Dict, List, Optional, Set, Tuple


class Edge:
    """A weighted connection between two station numbers.

    The weight (distance in meters) is exposed through the ``weight`` property.
    """

    __slots__ = ("source", "dest", "distance", "line")

    def __init__(self, source: int, dest: int, distance: float, line: str) -> None:
        self.source = source
        self.dest = dest
        self.distance = distance
        self.line = line

    @property
    def weight(self) -> float:
        """Edge weight, equal to the physical distance in meters."""
        return self.distance

    def __repr__(self) -> str:
        return f"Edge({self.source}->{self.dest}, {self.distance}m, {self.line!r})"


class Graph:
    """Weighted graph of subway stations with adjacency lists.

    Station numbers are assigned by the caller (see data_loader.build_graph).
    Each connection added with ``add_edge`` is traversable in both directions
    (subway segments are two-way); duplicate connections are stored only once.
    ``edge_count`` counts distinct connections (one per ``add_edge`` of a new
    connection), while the adjacency lists hold one directed entry per direction.
    """

    def __init__(self) -> None:
        self.adjacency: Dict[int, List[Edge]] = {}
        self.station_lines: Dict[str, List[str]] = {}
        self.station_to_number: Dict[str, int] = {}
        self.number_to_station: Dict[int, str] = {}
        self._edge_count = 0
        self._edge_keys: Set[Tuple[int, int, str]] = set()

    # ----- size information -------------------------------------------------
    @property
    def vertex_count(self) -> int:
        """Number of stations (vertices)."""
        return len(self.station_to_number)

    @property
    def edge_count(self) -> int:
        """Number of distinct connections (edges)."""
        return self._edge_count

    # ----- station management -----------------------------------------------
    def add_station(self, name: str, number: int, lines: Optional[List[str]] = None) -> None:
        """Register a station with its number and the lines it belongs to."""
        existing = self.station_to_number.get(name)
        if existing is not None and existing != number:
            raise ValueError(f"Station '{name}' already registered with number {existing}")
        self.station_to_number[name] = number
        self.number_to_station[number] = name
        self.adjacency.setdefault(number, [])
        if lines is not None:
            self.set_station_lines(name, lines)
        else:
            self.station_lines.setdefault(name, [])

    def set_station_lines(self, station_name: str, lines: List[str]) -> None:
        """Set the lines serving a station (duplicates removed, order kept)."""
        self.station_lines[station_name] = list(dict.fromkeys(lines))

    def get_station_lines(self, station_name: str) -> List[str]:
        """Return a copy of the lines serving a station."""
        return list(self.station_lines.get(station_name, []))

    def has_station(self, name: str) -> bool:
        return name in self.station_to_number

    def number_of(self, name: str) -> int:
        """Station number for a station name."""
        return self.station_to_number[name]

    def name_of(self, number: int) -> str:
        """Station name for a station number."""
        return self.number_to_station[number]

    def station_names(self) -> List[str]:
        """All station names, in registration order."""
        return list(self.station_to_number.keys())

    def all_lines(self) -> List[str]:
        """Sorted list of all line names appearing in the network."""
        lines = set()
        for station_lines in self.station_lines.values():
            lines.update(station_lines)
        return sorted(lines)

    # ----- connection management --------------------------------------------
    def _store_directed(self, edge: Edge) -> None:
        key = (edge.source, edge.dest, edge.line)
        if key in self._edge_keys:
            return
        self._edge_keys.add(key)
        self.adjacency.setdefault(edge.source, []).append(edge)
        self.adjacency.setdefault(edge.dest, [])

    def add_edge(self, edge: Edge) -> None:
        """Add a connection usable in both directions, registering endpoints if necessary."""
        forward = (edge.source, edge.dest, edge.line)
        backward = (edge.dest, edge.source, edge.line)
        if forward not in self._edge_keys and backward not in self._edge_keys:
            self._edge_count += 1
        self._store_directed(edge)
        if edge.source != edge.dest:
            self._store_directed(Edge(edge.dest, edge.source, edge.distance, edge.line))

    def adjacent_edges(self, number: int) -> List[Edge]:
        """Outgoing edges of a station number."""
        return self.adjacency.get(number, [])


@dataclass
class RouteSegment:
    """One ride between two adjacent stations on a single line."""

    start_station: str
    end_station: str
    distance_meters: float
    line: str


@dataclass
class Transfer:
    """A change of line at a station."""

    station: str
    line_names: List[str]


@dataclass
class Route:
    """A computed journey from the start station to the end station."""

    station_sequence: List[str]
    segments: List[RouteSegment]
    transfers: List[Transfer]
    total_distance_meters: float

    @property
    def transfer_count(self) -> int:
        return len(self.transfers)

    @property
    def lines(self) -> List[str]:
        """Unique line names used by the route, in order of use."""
        result: List[str] = []
        for segment in self.segments:
            if segment.line not in result:
                result.append(segment.line)
        return result


@dataclass
class Query:
    """A user query after validation."""

    start_station: str
    end_station: str
    mode: str
    max_transfers: Optional[int] = None
    line_preference: Optional[str] = None


@dataclass
class PathSummary:
    """Key figures extracted from a route."""

    total_distance_meters: float
    total_fare_yuan: int
    transfer_count: int
    estimated_time_minutes: float
