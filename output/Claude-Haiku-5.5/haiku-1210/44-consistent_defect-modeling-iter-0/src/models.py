"""Core data model classes: graph structures and station/line descriptors."""

from dataclasses import dataclass


class Edge:
    """A directed, weighted connection between two station numbers.

    Attributes:
        source: Station number of the origin of the connection.
        dest: Station number of the destination of the connection.
        distance: Physical distance in meters.
        line: Name of the subway line that operates the connection.
    """

    __slots__ = ("source", "dest", "distance", "line")

    def __init__(self, source, dest, distance, line):
        self.source = source
        self.dest = dest
        self.distance = float(distance)
        self.line = line

    @property
    def weight(self):
        """Edge weight used by shortest-path algorithms (equal to the distance in meters)."""
        return self.distance

    def __repr__(self):
        return f"Edge({self.source}->{self.dest}, {self.distance}m, line={self.line!r})"


class Graph:
    """Weighted directed graph stored as an adjacency list.

    Station numbers are assigned by the caller. Each connection is stored only
    in its listed direction. Station-to-line affiliations are kept by station name.

    Attributes:
        vertex_count: Number of vertices (stations) in the graph.
        edge_count: Number of directed edges in the graph.
        adjacency_list: dict mapping station number -> list of outgoing Edge objects.
        station_lines: dict mapping station name -> list of line names.
    """

    def __init__(self):
        self.vertex_count = 0
        self.edge_count = 0
        self.adjacency_list = {}
        self.station_lines = {}

    def add_vertex(self, vertex):
        """Add a vertex if it does not already exist."""
        if vertex not in self.adjacency_list:
            self.adjacency_list[vertex] = []
            self.vertex_count += 1

    def has_vertex(self, vertex):
        """Return True if the vertex exists in the graph."""
        return vertex in self.adjacency_list

    def add_edge(self, edge):
        """Add a directed edge, creating its endpoints when necessary.

        Raises:
            ValueError: If the edge has a negative distance.
        """
        if edge.distance < 0:
            raise ValueError(f"Edge distance must be non-negative: {edge!r}")
        self.add_vertex(edge.source)
        self.add_vertex(edge.dest)
        self.adjacency_list[edge.source].append(edge)
        self.edge_count += 1

    def get_edges(self, vertex):
        """Return the list of outgoing edges of a vertex (empty if unknown)."""
        return self.adjacency_list.get(vertex, [])

    def vertices(self):
        """Return the list of all vertex numbers."""
        return list(self.adjacency_list.keys())

    def set_station_lines(self, station_name, lines):
        """Record the lines serving a station (by station name)."""
        self.station_lines[station_name] = list(lines)

    def get_station_lines(self, station_name):
        """Return a copy of the lines serving a station (empty list if unknown)."""
        return list(self.station_lines.get(station_name, []))

    def is_transfer_station(self, station_name):
        """A station is a transfer station when it is served by more than one line."""
        return len(self.station_lines.get(station_name, [])) > 1


@dataclass
class Station:
    """Descriptive information about a station."""

    name: str
    station_id: str
    is_transfer_station: bool


@dataclass
class Line:
    """Descriptive information about a subway line."""

    name: str
    line_id: str
