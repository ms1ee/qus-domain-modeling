"""Graph data structures used by the subway network model.

Station numbers (vertices) are assigned by the caller, not by the Graph.
"""


class Edge:
    """An undirected weighted edge between two station numbers.

    Attributes:
        source: Station number of one endpoint.
        dest: Station number of the other endpoint.
        distance: Physical distance between the stations in meters.
        line: Name of the subway line that operates this segment.
    """

    __slots__ = ("source", "dest", "distance", "line")

    def __init__(self, source, dest, distance, line):
        self.source = source
        self.dest = dest
        self.distance = distance
        self.line = line

    @property
    def weight(self):
        """Edge weight used by shortest-path algorithms (equals the distance)."""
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
        raise ValueError(f"Vertex {vertex!r} is not an endpoint of {self!r}")

    def __repr__(self):
        return f"Edge({self.source!r}, {self.dest!r}, {self.distance!r}, {self.line!r})"


class Graph:
    """A weighted undirected graph stored as adjacency lists.

    Attributes:
        station_lines: Mapping from station name to the list of line names
            serving that station.
    """

    def __init__(self):
        self._adj = {}          # vertex -> list of incident Edge objects
        self._edges = []        # all edges, in insertion order
        self.station_lines = {}  # station name -> list of line names

    # ----- vertex management -------------------------------------------------
    def add_vertex(self, vertex):
        """Add a vertex if it is not already present."""
        self._adj.setdefault(vertex, [])

    def has_vertex(self, vertex):
        """Return True if the vertex exists in the graph."""
        return vertex in self._adj

    def vertices(self):
        """Return a list of all vertices."""
        return list(self._adj.keys())

    def set_station_lines(self, station_name, lines):
        """Record the lines serving a station (keyed by station name)."""
        self.station_lines[station_name] = list(lines)

    # ----- edge management ---------------------------------------------------
    def add_edge(self, edge):
        """Add an undirected edge, creating missing endpoint vertices."""
        self.add_vertex(edge.source)
        self.add_vertex(edge.dest)
        self._adj[edge.source].append(edge)
        if edge.dest != edge.source:
            self._adj[edge.dest].append(edge)
        self._edges.append(edge)

    def adj(self, vertex):
        """Return the list of edges incident to ``vertex``."""
        return self._adj.get(vertex, [])

    def edges(self):
        """Return a list of all edges."""
        return list(self._edges)

    # ----- statistics --------------------------------------------------------
    def V(self):
        """Number of vertices."""
        return len(self._adj)

    def E(self):
        """Number of edges."""
        return len(self._edges)

    def __contains__(self, vertex):
        return self.has_vertex(vertex)

    def __repr__(self):
        return f"Graph(V={self.V()}, E={self.E()})"
