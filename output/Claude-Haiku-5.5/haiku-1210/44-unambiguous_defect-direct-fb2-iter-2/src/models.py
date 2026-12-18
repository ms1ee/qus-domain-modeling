"""Graph data structures used to model the subway network.

Vertices are station numbers (assigned by the caller). The graph is a
weighted undirected graph stored as adjacency lists.
"""


class Edge:
    """An undirected weighted edge between two station numbers.

    Attributes:
        source: Station number of one endpoint.
        dest: Station number of the other endpoint.
        distance: Physical distance in meters.
        line: Name of the subway line this connection belongs to.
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
        """Edge weight used by shortest-path algorithms (equals the distance)."""
        return self.distance

    def other(self, vertex):
        """Return the endpoint of this edge opposite to ``vertex``."""
        if vertex == self.source:
            return self.dest
        if vertex == self.dest:
            return self.source
        raise ValueError(f"Vertex {vertex!r} is not an endpoint of this edge")

    def __repr__(self):
        return f"Edge({self.source!r}, {self.dest!r}, {self.distance!r}, {self.line!r})"


class Graph:
    """Weighted undirected graph with adjacency lists.

    Attributes:
        station_lines: dict mapping station name -> list of line names.
    """

    def __init__(self):
        self._adj = {}      # vertex -> list[Edge]
        self._edges = []    # list[Edge]
        self.station_lines = {}

    # ----- vertices -------------------------------------------------------
    def add_vertex(self, vertex):
        """Add a vertex if it does not already exist."""
        if vertex not in self._adj:
            self._adj[vertex] = []

    def has_vertex(self, vertex):
        """Return True if the vertex exists in the graph."""
        return vertex in self._adj

    def set_station_lines(self, station_name, lines):
        """Record the (de-duplicated, order-preserving) lines of a station."""
        unique = []
        for line in lines:
            if line not in unique:
                unique.append(line)
        self.station_lines[station_name] = unique

    # ----- edges ----------------------------------------------------------
    def add_edge(self, edge):
        """Add an undirected edge, registering both endpoints as vertices."""
        self.add_vertex(edge.source)
        self.add_vertex(edge.dest)
        self._adj[edge.source].append(edge)
        if edge.dest != edge.source:
            self._adj[edge.dest].append(edge)
        self._edges.append(edge)

    def adj(self, vertex):
        """Return the list of edges incident to ``vertex``."""
        try:
            return self._adj[vertex]
        except KeyError:
            raise KeyError(f"Unknown vertex {vertex!r}") from None

    def degree(self, vertex):
        """Return the number of edges incident to ``vertex``."""
        return len(self.adj(vertex))

    # ----- queries --------------------------------------------------------
    def vertices(self):
        """Return a list of all vertices."""
        return list(self._adj)

    def edges(self):
        """Return a list of all edges."""
        return list(self._edges)

    def vertex_count(self):
        """Return the number of vertices (V)."""
        return len(self._adj)

    def edge_count(self):
        """Return the number of edges (E)."""
        return len(self._edges)
