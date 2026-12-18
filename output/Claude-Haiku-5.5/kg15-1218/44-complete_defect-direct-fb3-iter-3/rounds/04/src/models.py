"""Core graph data structures used to model the subway network.

Station identifiers (vertices) are integers assigned by the caller
(see ``data_manager.SubwayNetwork``); the graph itself only stores
numbers and edges. Station names are kept in ``Graph.station_lines``
for line-membership queries.
"""

from collections import OrderedDict  # noqa: F401  (kept for potential ordered extensions)


class Edge:
    """An undirected, weighted connection between two stations.

    Attributes:
        source: Station number of one endpoint.
        dest: Station number of the other endpoint.
        distance: Physical distance between the stations in meters.
        line: Name of the subway line this connection belongs to.
    """

    __slots__ = ("source", "dest", "distance", "line")

    def __init__(self, source, dest, distance, line):
        self.source = source
        self.dest = dest
        self.distance = distance
        self.line = line

    @property
    def weight(self):
        """Edge weight used by path algorithms (equal to the distance in meters)."""
        return self.distance

    def other(self, vertex):
        """Return the endpoint of this edge opposite to ``vertex``.

        Raises:
            ValueError: If ``vertex`` is not an endpoint of this edge.
        """
        if vertex == self.source:
            return self.dest
        if vertex == self.dest:
            return self.source
        raise ValueError(f"vertex {vertex!r} is not an endpoint of edge {self!r}")

    def __repr__(self):
        return (
            f"Edge(source={self.source!r}, dest={self.dest!r}, "
            f"distance={self.distance!r}, line={self.line!r})"
        )


class Graph:
    """Weighted undirected graph with adjacency lists.

    Vertices are station numbers chosen by the caller. The graph also keeps
    ``station_lines``, a mapping from station name to the list of lines that
    serve the station, which is used for transfer-station handling.
    """

    def __init__(self):
        self._adj = {}       # vertex -> list[Edge]
        self._edges = []     # all edges, each stored once
        self.station_lines = {}  # station name -> list[str]

    # ----- vertex management -------------------------------------------------
    def add_vertex(self, vertex):
        """Add a vertex if it does not already exist."""
        if vertex not in self._adj:
            self._adj[vertex] = []

    def has_vertex(self, vertex):
        """Return True if ``vertex`` is part of the graph."""
        return vertex in self._adj

    def vertices(self):
        """Return a list of all vertices in insertion order."""
        return list(self._adj)

    @property
    def num_vertices(self):
        return len(self._adj)

    @property
    def num_edges(self):
        return len(self._edges)

    # ----- edge management ---------------------------------------------------
    def add_edge(self, edge):
        """Add an undirected edge, creating missing endpoints as needed."""
        self.add_vertex(edge.source)
        self.add_vertex(edge.dest)
        self._adj[edge.source].append(edge)
        if edge.dest != edge.source:
            self._adj[edge.dest].append(edge)
        self._edges.append(edge)

    def adj(self, vertex):
        """Return the list of edges incident to ``vertex`` (empty if unknown)."""
        return self._adj.get(vertex, [])

    def edges(self):
        """Return a list of all edges in the graph."""
        return list(self._edges)

    def edges_between(self, a, b):
        """Return all edges connecting vertices ``a`` and ``b``."""
        result = []
        for edge in self._adj.get(a, []):
            if edge.other(a) == b:
                result.append(edge)
        return result

    # ----- station line information -----------------------------------------
    def set_station_lines(self, station_name, lines):
        """Set the list of lines serving a station (by station name)."""
        self.station_lines[station_name] = list(lines)

    def get_station_lines(self, station_name):
        """Return a copy of the lines serving a station (empty if unknown)."""
        return list(self.station_lines.get(station_name, []))
