"""Core data structures: weighted undirected graph, edges and routes."""

from dataclasses import dataclass, field


class Edge:
    """An undirected weighted connection between two stations.

    Attributes:
        source: station number of one endpoint.
        dest: station number of the other endpoint.
        distance: actual distance in meters.
        line: name of the subway line operating this connection.
    """

    def __init__(self, source: str, dest: str, distance, line: str):
        if isinstance(distance, bool) or not isinstance(distance, (int, float)):
            raise TypeError("edge distance must be a number of meters")
        if distance < 0:
            raise ValueError("edge distance must not be negative")
        self.source = source
        self.dest = dest
        self.distance = distance
        self.line = line

    @property
    def weight(self):
        """Edge weight used by shortest-path search (equal to the distance in meters)."""
        return self.distance

    def other(self, vertex):
        """Return the endpoint opposite to `vertex`.

        Raises:
            ValueError: If `vertex` is not an endpoint of this edge.
        """
        if vertex == self.source:
            return self.dest
        if vertex == self.dest:
            return self.source
        raise ValueError(f"vertex {vertex!r} is not an endpoint of {self!r}")

    def __repr__(self) -> str:
        return f"Edge({self.source!r}, {self.dest!r}, {self.distance!r}, {self.line!r})"


class Graph:
    """Weighted undirected graph represented with adjacency lists.

    Station numbers are assigned by the caller (see SubwayNetwork); the graph
    only stores vertices, edges and the lines serving each station name.

    Attributes:
        adjacency_list: dict mapping station number -> list of incident Edge objects.
        station_lines: dict mapping station name -> list of line names.
    """

    def __init__(self):
        self.adjacency_list = {}
        self.station_lines = {}
        self._edge_count = 0

    @property
    def vertex_count(self) -> int:
        """Number of vertices (stations) in the graph."""
        return len(self.adjacency_list)

    @property
    def edge_count(self) -> int:
        """Number of undirected edges in the graph."""
        return self._edge_count

    def add_vertex(self, station_number: str) -> None:
        """Add a vertex if it does not exist yet."""
        self.adjacency_list.setdefault(station_number, [])

    def has_vertex(self, station_number: str) -> bool:
        """Return True if the vertex exists."""
        return station_number in self.adjacency_list

    def vertices(self) -> list:
        """Return the list of station numbers in insertion order."""
        return list(self.adjacency_list.keys())

    def set_station_lines(self, station_name: str, lines) -> None:
        """Record the list of lines serving a station (keyed by station name)."""
        self.station_lines[station_name] = list(lines)

    def add_edge(self, edge: Edge) -> None:
        """Add an undirected edge, creating its endpoint vertices if needed."""
        if not isinstance(edge, Edge):
            raise TypeError("add_edge expects an Edge instance")
        self.add_vertex(edge.source)
        self.add_vertex(edge.dest)
        self.adjacency_list[edge.source].append(edge)
        if edge.dest != edge.source:
            self.adjacency_list[edge.dest].append(edge)
        self._edge_count += 1

    def adjacent(self, station_number: str) -> list:
        """Return the edges incident to a vertex (empty list if unknown)."""
        return self.adjacency_list.get(station_number, [])


@dataclass
class Route:
    """A computed travel route with its derived statistics.

    Attributes:
        station_sequence: station names from start to end.
        total_distance: total distance in meters.
        transfer_count: number of line changes along the route.
        estimated_time: estimated travel time in minutes.
        involved_lines: ordered unique line names used by the route.
        transfer_details: list of dicts with keys station, from_line, to_line.
        segments: list of dicts with keys line, from, to, stations (consecutive same-line runs).
    """

    station_sequence: list
    total_distance: float
    transfer_count: int
    estimated_time: float
    involved_lines: list
    transfer_details: list = field(default_factory=list)
    segments: list = field(default_factory=list)
