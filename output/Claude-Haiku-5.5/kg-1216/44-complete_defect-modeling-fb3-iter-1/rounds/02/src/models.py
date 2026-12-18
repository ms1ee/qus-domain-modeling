"""Core data structures: weighted undirected graph, edges, and route results."""

from dataclasses import dataclass, field


class Edge:
    """A weighted, line-labelled connection between two stations.

    source and dest are station numbers assigned by the caller.
    weight is the physical distance in meters.
    """

    __slots__ = ("source", "dest", "distance", "line")

    def __init__(self, source, dest, distance, line):
        self.source = source
        self.dest = dest
        self.distance = distance
        self.line = line

    @property
    def weight(self):
        """Edge weight used by shortest-path algorithms (equal to distance in meters)."""
        return self.distance

    def reversed(self):
        """Return the same connection seen from the other endpoint."""
        return Edge(self.dest, self.source, self.distance, self.line)

    def __repr__(self):
        return f"Edge({self.source}->{self.dest}, {self.distance} m, line={self.line!r})"


class Graph:
    """Weighted undirected graph using adjacency lists.

    Vertices are station numbers. Station names and their line affiliations are
    kept in station_lines, keyed by station name.
    """

    def __init__(self):
        self._adjacency = {}
        self.station_lines = {}
        self._edge_count = 0

    def add_vertex(self, vertex):
        """Ensure that a station number exists as a vertex of the graph."""
        self._adjacency.setdefault(vertex, [])

    def set_station_lines(self, station_name, lines):
        """Record the subway lines that serve a station (identified by name)."""
        self.station_lines[station_name] = list(lines)

    def add_edge(self, edge):
        """Add an undirected edge; it is stored in both endpoints' adjacency lists."""
        if edge.source == edge.dest:
            raise ValueError("Self-loops are not allowed in the subway graph")
        self.add_vertex(edge.source)
        self.add_vertex(edge.dest)
        self._adjacency[edge.source].append(edge)
        self._adjacency[edge.dest].append(edge.reversed())
        self._edge_count += 1

    def adjacent(self, vertex):
        """Return the list of edges leaving a vertex (empty list if unknown)."""
        return self._adjacency.get(vertex, [])

    def has_vertex(self, vertex):
        return vertex in self._adjacency

    def vertices(self):
        return list(self._adjacency.keys())

    @property
    def node_count(self):
        return len(self._adjacency)

    @property
    def edge_count(self):
        return self._edge_count


@dataclass(frozen=True)
class Station:
    """A subway station as seen by the rest of the system."""

    id: str
    name: str
    is_transfer_station: bool


@dataclass(frozen=True)
class Line:
    """A subway line, identified by its name."""

    name: str


@dataclass
class Segment:
    """A maximal run of consecutive stations travelled on the same line."""

    line: str
    start: str
    end: str
    distance_m: float
    stop_count: int


@dataclass
class Transfer:
    """A change of line at a station."""

    station: str
    from_line: str
    to_line: str


@dataclass
class Route:
    """The result of a route query."""

    start: str
    end: str
    mode: str
    stations: list = field(default_factory=list)
    segments: list = field(default_factory=list)
    transfers: list = field(default_factory=list)
    total_distance_m: float = 0.0
    transfer_count: int = 0
    fare_yuan: int = 0
    estimated_time_min: float = 0.0

    @property
    def lines(self):
        """Ordered list of unique line names used by the route."""
        seen = []
        for segment in self.segments:
            if segment.line not in seen:
                seen.append(segment.line)
        return seen
