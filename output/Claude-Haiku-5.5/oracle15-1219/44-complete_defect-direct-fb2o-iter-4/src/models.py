"""Core graph data structures: weighted undirected graph with adjacency lists.

Station numbers (vertices) are assigned by the caller. The Graph stores the
station-name to line-list mapping for convenience.
"""


class Edge:
    """A weighted, undirected connection between two stations on a line.

    Attributes:
        source: Station number of one endpoint.
        dest: Station number of the other endpoint.
        distance: Physical distance in meters.
        line: Name of the subway line operating this connection.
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
        """Return the endpoint opposite to ``vertex``.

        Raises:
            ValueError: If ``vertex`` is not an endpoint of this edge.
        """
        if vertex == self.source:
            return self.dest
        if vertex == self.dest:
            return self.source
        raise ValueError(f"Vertex {vertex} is not an endpoint of this edge")

    def __repr__(self):
        return (f"Edge({self.source}, {self.dest}, distance={self.distance}, "
                f"line={self.line!r})")


class Graph:
    """Weighted undirected graph implemented with adjacency lists.

    Attributes:
        station_lines: dict mapping station name to the list of line names it belongs to.
    """

    def __init__(self):
        self._adj = {}
        self._edges = []
        self.station_lines = {}

    # ----- station line bookkeeping -------------------------------------
    def set_station_lines(self, station_name, lines):
        """Record the lines serving a station (replaces previous value)."""
        self.station_lines[station_name] = list(lines)

    # ----- vertices ------------------------------------------------------
    def add_vertex(self, vertex):
        """Ensure a vertex (station number) exists in the graph."""
        self._adj.setdefault(vertex, [])

    def has_vertex(self, vertex):
        """Return True if the vertex exists."""
        return vertex in self._adj

    def vertices(self):
        """Return a list of all vertices."""
        return list(self._adj.keys())

    # ----- edges ---------------------------------------------------------
    def add_edge(self, edge):
        """Add an undirected edge, registering both endpoints as vertices."""
        self.add_vertex(edge.source)
        self.add_vertex(edge.dest)
        self._adj[edge.source].append(edge)
        if edge.dest != edge.source:
            self._adj[edge.dest].append(edge)
        self._edges.append(edge)

    def adjacent(self, vertex):
        """Return the list of edges incident to ``vertex``."""
        return self._adj.get(vertex, [])

    def edges(self):
        """Return a list of all edges (each undirected edge appears once)."""
        return list(self._edges)

    def num_vertices(self):
        """Return the number of vertices."""
        return len(self._adj)

    def num_edges(self):
        """Return the number of edges."""
        return len(self._edges)
