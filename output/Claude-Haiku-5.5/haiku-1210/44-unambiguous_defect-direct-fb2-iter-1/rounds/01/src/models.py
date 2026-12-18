"""Core graph data structures and shared name-normalisation helpers."""

import re
import unicodedata


def normalize_line_name(name):
    """Return a canonical comparison key for a line name.

    "Line 1", "line1", " LINE 1 " and "1" all map to "line1".
    """
    text = unicodedata.normalize("NFKC", str(name)).strip().lower()
    text = re.sub(r"\s+", "", text)
    if text.isdigit():
        text = "line" + text
    return text


class Edge:
    """A weighted, undirected connection between two stations on one line.

    Attributes:
        source: station number of one endpoint.
        dest: station number of the other endpoint.
        distance: physical distance in meters (also exposed as ``weight``).
        line: name of the subway line the connection belongs to.

    Path search also creates transient "transfer" edges (source == dest,
    distance 0) that represent changing lines at a station. Such edges are
    never stored inside a Graph.
    """

    __slots__ = ("source", "dest", "distance", "line")

    def __init__(self, source, dest, distance, line):
        self.source = source
        self.dest = dest
        self.distance = distance
        self.line = line

    @property
    def weight(self):
        """Edge weight used by shortest-path algorithms (equal to distance)."""
        return self.distance

    def other(self, vertex):
        """Return the endpoint opposite to ``vertex``."""
        if vertex == self.source:
            return self.dest
        if vertex == self.dest:
            return self.source
        raise ValueError(f"vertex {vertex!r} is not an endpoint of {self!r}")

    def is_transfer(self):
        """True if this edge represents a line change at a single station."""
        return self.source == self.dest

    def __repr__(self):
        return f"Edge({self.source!r}, {self.dest!r}, {self.distance!r}, {self.line!r})"


class Graph:
    """Weighted undirected graph stored as adjacency lists.

    Station numbers are assigned by the caller. The graph additionally keeps
    ``station_lines``, a mapping from station name to the list of line names
    that serve the station.
    """

    def __init__(self):
        self._adj = {}          # vertex -> list[Edge]
        self._edges = []        # all stored edges, each exactly once
        self.station_lines = {}  # station name -> list[str]

    def add_vertex(self, vertex):
        """Add a vertex if it does not already exist."""
        self._adj.setdefault(vertex, [])

    def has_vertex(self, vertex):
        """Return True if the vertex exists in the graph."""
        return vertex in self._adj

    def add_edge(self, edge):
        """Add an undirected edge; both endpoints are created if missing."""
        if not isinstance(edge, Edge):
            raise TypeError("add_edge expects an Edge instance")
        if isinstance(edge.distance, bool) or not isinstance(edge.distance, (int, float)):
            raise TypeError("edge distance must be numeric")
        if edge.distance < 0:
            raise ValueError("edge distance must not be negative")
        self.add_vertex(edge.source)
        self.add_vertex(edge.dest)
        self._adj[edge.source].append(edge)
        if edge.dest != edge.source:
            self._adj[edge.dest].append(edge)
        self._edges.append(edge)

    def adj(self, vertex):
        """Return the list of edges incident to ``vertex`` (empty if unknown)."""
        return self._adj.get(vertex, [])

    def vertices(self):
        """Return a list of all vertices."""
        return list(self._adj.keys())

    def edges(self):
        """Return a list of all stored edges."""
        return list(self._edges)

    def vertex_count(self):
        """Number of vertices."""
        return len(self._adj)

    def edge_count(self):
        """Number of stored edges."""
        return len(self._edges)

    def set_station_lines(self, station_name, lines):
        """Replace the list of lines serving a station."""
        self.station_lines[station_name] = [str(line) for line in lines]

    def get_station_lines(self, station_name):
        """Return a copy of the lines serving a station (empty if unknown)."""
        return list(self.station_lines.get(station_name, []))
