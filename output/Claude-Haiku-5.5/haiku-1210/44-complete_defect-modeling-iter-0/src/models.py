"""Core data models: weighted undirected graph, edges, routes and summaries."""

from dataclasses import dataclass, field
from typing import List, Optional


class Edge:
    """A weighted, line-labelled connection between two station numbers.

    Attributes:
        source: Station number of one endpoint.
        dest: Station number of the other endpoint.
        distance: Physical distance in meters (also used as the edge weight).
        line: Name of the subway line operating this connection.
    """

    __slots__ = ("source", "dest", "distance", "line")

    def __init__(self, source, dest, distance, line):
        if distance < 0:
            raise ValueError("Edge distance must be non-negative")
        self.source = source
        self.dest = dest
        self.distance = distance
        self.line = line

    @property
    def weight(self):
        """Edge weight used by shortest-path algorithms (distance in meters)."""
        return self.distance

    def other_end(self, vertex):
        """Return the endpoint opposite to ``vertex``.

        Args:
            vertex: One of the two station numbers of this edge.

        Returns:
            The station number at the other end of the edge.

        Raises:
            ValueError: If ``vertex`` is not an endpoint of this edge.
        """
        if vertex == self.source:
            return self.dest
        if vertex == self.dest:
            return self.source
        raise ValueError(f"Vertex {vertex} is not an endpoint of this edge")

    def __repr__(self):
        return f"Edge({self.source}, {self.dest}, {self.distance}, {self.line!r})"


class Graph:
    """Weighted undirected graph of subway stations.

    Station numbers are assigned by the caller (see ``network_builder``); the
    graph only stores the mapping it is given. Each station may serve several
    lines, which are kept in ``station_lines``.

    Attributes:
        station_lines: dict mapping station name to a list of line names.
        station_to_number: dict mapping station name to station number.
        number_to_station: dict mapping station number to station name.
    """

    def __init__(self):
        self._adj = {}
        self._edge_count = 0
        self.station_lines = {}
        self.station_to_number = {}
        self.number_to_station = {}

    # ----- station management -------------------------------------------
    def add_station(self, name, number):
        """Register a station name with an externally assigned number.

        Args:
            name: Official station name.
            number: Integer identifier chosen by the caller.

        Raises:
            ValueError: If the name or number is already registered.
        """
        if name in self.station_to_number:
            raise ValueError(f"Station '{name}' is already registered")
        if number in self.number_to_station:
            raise ValueError(f"Station number {number} is already in use")
        self.station_to_number[name] = number
        self.number_to_station[number] = name
        self._adj.setdefault(number, [])
        self.station_lines.setdefault(name, [])

    def has_station(self, name):
        """Return True if a station with this name is registered."""
        return name in self.station_to_number

    def set_station_lines(self, station_name, lines):
        """Replace the list of lines serving a station.

        Args:
            station_name: Station name.
            lines: Iterable of line names (duplicates are removed, order kept).
        """
        self.station_lines[station_name] = list(dict.fromkeys(str(x) for x in lines))

    def add_station_line(self, station_name, line):
        """Add a line to a station's served lines if not already present."""
        lines = self.station_lines.setdefault(station_name, [])
        if line not in lines:
            lines.append(line)

    def get_station_lines(self, station_name):
        """Return a copy of the lines serving a station."""
        return list(self.station_lines.get(station_name, []))

    def is_transfer_station(self, station_name):
        """Return True if the station is served by more than one line."""
        return len(self.station_lines.get(station_name, [])) > 1

    # ----- edge management ------------------------------------------------
    def add_vertex(self, number):
        """Ensure a vertex exists in the adjacency structure."""
        self._adj.setdefault(number, [])

    def has_vertex(self, number):
        """Return True if the station number exists in the graph."""
        return number in self._adj

    def add_edge(self, edge):
        """Add an undirected edge, creating endpoint vertices if needed.

        Args:
            edge: An ``Edge`` instance.
        """
        self.add_vertex(edge.source)
        self.add_vertex(edge.dest)
        self._adj[edge.source].append(edge)
        if edge.dest != edge.source:
            self._adj[edge.dest].append(edge)
        self._edge_count += 1

    def adjacent(self, number):
        """Return the list of edges incident to a station number."""
        return self._adj.get(number, [])

    def get_edge(self, a, b):
        """Return the first edge joining two station numbers, or None."""
        for edge in self._adj.get(a, []):
            if edge.other_end(a) == b:
                return edge
        return None

    def vertices(self):
        """Return a list of all station numbers."""
        return list(self._adj.keys())

    def all_lines(self):
        """Return a sorted list of every line name present in the graph."""
        lines = set()
        for line_list in self.station_lines.values():
            lines.update(line_list)
        for edges in self._adj.values():
            for edge in edges:
                lines.add(edge.line)
        return sorted(lines)

    @property
    def station_count(self):
        """Number of registered stations."""
        return len(self.station_to_number)

    @property
    def connection_count(self):
        """Number of undirected connections (edges)."""
        return self._edge_count


@dataclass
class Transfer:
    """A line change at a station along a route."""

    station: str
    from_line: str
    to_line: str


@dataclass
class Query:
    """A passenger query and the options it was run with."""

    start_station: str
    end_station: str
    mode: str
    max_transfers: Optional[int] = None
    line_preference: Optional[str] = None


@dataclass
class Route:
    """A computed journey from one station to another.

    Attributes:
        station_sequence: Ordered station names from start to end.
        total_distance_meters: Sum of the segment distances in meters.
        transfer_count: Number of line changes along the route.
        estimated_time_minutes: Estimated travel time in minutes.
        involved_lines: Unique line names used, in order of first use.
        transfers: Details of every transfer.
        edges: Edges traversed, one per consecutive station pair.
    """

    station_sequence: List[str]
    total_distance_meters: float
    transfer_count: int
    estimated_time_minutes: float
    involved_lines: List[str]
    transfers: List[Transfer] = field(default_factory=list)
    edges: List[Edge] = field(default_factory=list)


@dataclass
class Summary:
    """Key figures extracted from a route."""

    total_distance_km: float
    total_fare: int
    transfer_count: int
    estimated_time_minutes: float
