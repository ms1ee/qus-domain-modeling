"""Core data models: stations, lines, weighted directed edges and the graph."""

from dataclasses import dataclass


@dataclass
class Station:
    """A subway station."""

    station_id: int
    name: str
    station_number: str
    is_transfer_station: bool = False


@dataclass
class Line:
    """A subway line."""

    name: str
    line_code: str


class Edge:
    """A weighted directed edge between two station numbers.

    Attributes:
        source: Station number of the origin.
        dest: Station number of the destination.
        distance: Distance in meters (used as the edge weight).
        line: Name of the subway line this connection belongs to.
    """

    __slots__ = ("source", "dest", "distance", "line")

    def __init__(self, source, dest, distance, line):
        self.source = source
        self.dest = dest
        self.distance = float(distance)
        self.line = line

    @property
    def weight(self):
        """Edge weight, equal to the distance in meters."""
        return self.distance

    def __repr__(self):
        return f"Edge({self.source}->{self.dest}, {self.distance}m, {self.line!r})"


class Graph:
    """Weighted directed graph with adjacency lists.

    Station numbers are assigned by the caller. The graph only stores
    adjacency and the line membership of each station name.
    """

    def __init__(self):
        self._adj = {}
        self._edge_count = 0
        # station name -> list of line names serving that station
        self.station_lines = {}

    def set_station_lines(self, station_name, lines):
        """Record the lines serving a station."""
        self.station_lines[station_name] = list(lines)

    def add_vertex(self, v):
        """Ensure a station number exists as a vertex."""
        self._adj.setdefault(v, [])

    def add_edge(self, edge):
        """Add a directed edge to the graph."""
        if not isinstance(edge, Edge):
            raise TypeError("add_edge expects an Edge instance")
        self.add_vertex(edge.source)
        self.add_vertex(edge.dest)
        self._adj[edge.source].append(edge)
        self._edge_count += 1

    def adj(self, v):
        """Return the outgoing edges of vertex v."""
        return self._adj.get(v, [])

    def has_vertex(self, v):
        """Return True if v is a vertex of the graph."""
        return v in self._adj

    def vertices(self):
        """Return the list of vertices (station numbers)."""
        return list(self._adj.keys())

    @property
    def node_count(self):
        """Number of vertices."""
        return len(self._adj)

    @property
    def edge_count(self):
        """Number of directed edges."""
        return self._edge_count

    def clear(self):
        """Remove all vertices, edges and station line information."""
        self._adj = {}
        self._edge_count = 0
        self.station_lines = {}
