"""Core graph data structures for the subway network."""


class Edge:
    """A weighted, line-labelled connection between two stations.

    Attributes:
        source: Station number of one endpoint.
        dest: Station number of the other endpoint.
        distance: Physical distance in meters.
        line: Name of the subway line operating this connection.
        weight: Edge weight used by path algorithms (equal to distance).
    """

    def __init__(self, source, dest, distance, line):
        self.source = source
        self.dest = dest
        self.distance = distance
        self.line = line
        self.weight = distance

    def other(self, vertex):
        """Return the endpoint of this edge that is not ``vertex``.

        Raises:
            ValueError: If ``vertex`` is not an endpoint of this edge.
        """
        if vertex == self.source:
            return self.dest
        if vertex == self.dest:
            return self.source
        raise ValueError(f"Vertex {vertex} is not an endpoint of edge {self!r}")

    def __repr__(self):
        return (f"Edge({self.source}, {self.dest}, distance={self.distance}, "
                f"line={self.line!r})")


class Graph:
    """Weighted undirected graph stored as adjacency lists.

    Vertices are station numbers chosen by the caller. The graph also keeps
    ``station_lines``, a mapping from station name to the lines serving it,
    which is used for transfer detection and data checks.
    """

    def __init__(self):
        self._adj = {}
        self._edge_count = 0
        self.station_lines = {}

    def add_vertex(self, vertex):
        """Add a vertex if it does not already exist."""
        if vertex not in self._adj:
            self._adj[vertex] = []

    def has_vertex(self, vertex):
        """Return True if the vertex exists in the graph."""
        return vertex in self._adj

    def vertices(self):
        """Return a sorted list of all vertices."""
        return sorted(self._adj)

    def num_vertices(self):
        """Return the number of vertices."""
        return len(self._adj)

    def num_edges(self):
        """Return the number of undirected edges that were added."""
        return self._edge_count

    def adj(self, vertex):
        """Return the list of edges incident to ``vertex`` (empty if unknown)."""
        return self._adj.get(vertex, [])

    def neighbors(self, vertex):
        """Return the neighbouring vertices of ``vertex``."""
        return [edge.other(vertex) for edge in self.adj(vertex)]

    def has_edge(self, u, v):
        """Return True if an edge connects vertices u and v."""
        return any(edge.other(u) == v for edge in self.adj(u))

    def add_edge(self, edge):
        """Add an undirected edge, registering both endpoints as vertices."""
        self.add_vertex(edge.source)
        self.add_vertex(edge.dest)
        self._adj[edge.source].append(edge)
        if edge.dest != edge.source:
            self._adj[edge.dest].append(edge)
        self._edge_count += 1

    def set_station_lines(self, station_name, lines):
        """Record the lines serving a station (by name)."""
        self.station_lines[station_name] = list(lines)
