"""Core graph data models for the subway network.

The graph is an undirected weighted graph. Station identifiers (integers) are
assigned by the caller, typically ``SubwayNetwork``. Each undirected edge is
stored twice in the adjacency lists, once per direction, so that traversal
code can always read ``edge.dest`` as the neighbour of ``edge.source``.
"""


class Edge:
    """A weighted connection between two stations on a subway line.

    Attributes:
        source: Station number of the starting end of the edge.
        dest: Station number of the other end of the edge.
        distance: Distance in meters.
        line: Name of the subway line the connection belongs to.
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

    def __repr__(self):
        return (
            f"Edge({self.source!r}, {self.dest!r}, "
            f"{self.distance!r}, {self.line!r})"
        )


class Graph:
    """Weighted undirected graph with adjacency lists.

    Attributes:
        station_lines: Mapping of station name to the list of line names that
            serve the station.
    """

    def __init__(self):
        self._adj = {}
        self._edges = []
        self.station_lines = {}

    def add_vertex(self, v):
        """Add a vertex (station number) if it does not already exist."""
        if v not in self._adj:
            self._adj[v] = []

    def set_station_lines(self, station_name, lines):
        """Record the lines serving a station, replacing any previous value."""
        self.station_lines[station_name] = list(lines)

    def add_edge(self, edge):
        """Add an undirected edge to the graph.

        Args:
            edge: An ``Edge`` whose source and dest are station numbers.

        Raises:
            ValueError: If the edge is a self-loop.
        """
        if edge.source == edge.dest:
            raise ValueError(f"Self-loop edge is not allowed: {edge!r}")
        self.add_vertex(edge.source)
        self.add_vertex(edge.dest)
        self._adj[edge.source].append(edge)
        self._adj[edge.dest].append(
            Edge(edge.dest, edge.source, edge.distance, edge.line)
        )
        self._edges.append(edge)

    def adj(self, v):
        """Return the list of edges leaving vertex ``v`` (empty if unknown)."""
        return self._adj.get(v, [])

    def has_vertex(self, v):
        """Return True if vertex ``v`` exists in the graph."""
        return v in self._adj

    def vertices(self):
        """Return a list of all vertices."""
        return list(self._adj.keys())

    def edges(self):
        """Return the list of undirected edges as originally added."""
        return list(self._edges)

    @property
    def num_vertices(self):
        """Number of vertices in the graph."""
        return len(self._adj)

    @property
    def num_edges(self):
        """Number of undirected edges in the graph."""
        return len(self._edges)
