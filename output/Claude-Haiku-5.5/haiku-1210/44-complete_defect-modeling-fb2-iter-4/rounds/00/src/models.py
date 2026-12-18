"""Graph data structures for the subway network.

Station numbers (integers) are assigned by the caller; the Graph only
stores adjacency information keyed by those numbers. Station names and
the lines serving each station are kept in ``Graph.station_lines``.
"""


class Edge:
    """A weighted, undirected connection between two stations on one line."""

    __slots__ = ("source", "dest", "distance", "line")

    def __init__(self, source, dest, distance, line):
        self.source = source      # station number
        self.dest = dest          # station number
        self.distance = distance  # metres
        self.line = line          # line name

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
        raise ValueError(f"vertex {vertex} is not an endpoint of this edge")

    def __repr__(self):
        return (f"Edge({self.source}, {self.dest}, "
                f"distance={self.distance}, line={self.line!r})")


class Graph:
    """Weighted undirected graph represented with adjacency lists."""

    def __init__(self):
        self._adjacency = {}      # station number -> list[Edge]
        self._edges = []          # every edge exactly once
        self.station_lines = {}   # station name -> list[line name]

    def set_station_lines(self, station_name, lines):
        """Record the lines that serve ``station_name``."""
        self.station_lines[station_name] = list(lines)

    def add_vertex(self, vertex):
        """Ensure ``vertex`` exists in the graph."""
        self._adjacency.setdefault(vertex, [])

    def add_edge(self, edge):
        """Add an undirected edge, registering both endpoints if needed."""
        self.add_vertex(edge.source)
        self.add_vertex(edge.dest)
        self._adjacency[edge.source].append(edge)
        if edge.dest != edge.source:
            self._adjacency[edge.dest].append(edge)
        self._edges.append(edge)

    def adj(self, vertex):
        """Return the list of edges incident to ``vertex`` (empty if unknown)."""
        return self._adjacency.get(vertex, [])

    def has_vertex(self, vertex):
        """Return True if ``vertex`` is part of the graph."""
        return vertex in self._adjacency

    def vertices(self):
        """Return all station numbers in insertion order."""
        return list(self._adjacency.keys())

    def edges(self):
        """Return a copy of the list of all edges."""
        return list(self._edges)

    def degree(self, vertex):
        """Number of edges incident to ``vertex``."""
        return len(self.adj(vertex))

    @property
    def num_vertices(self):
        return len(self._adjacency)

    @property
    def num_edges(self):
        return len(self._edges)
