"""Core graph data structures: edges and an undirected weighted graph."""


def normalize_distance(value):
    """Validate a distance value and return it as a positive integer (meters).

    Args:
        value: int, or float with an integral value.

    Returns:
        int: The validated distance in meters.

    Raises:
        ValueError: If the value is not a positive whole number.
    """
    if isinstance(value, bool):
        raise ValueError(f"distance must be a positive integer, got {value!r}")
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    if not isinstance(value, int) or value <= 0:
        raise ValueError(f"distance must be a positive integer number of meters, got {value!r}")
    return value


class Edge:
    """An undirected weighted edge between two stations on a subway line.

    Attributes:
        source: Station number of one endpoint.
        dest: Station number of the other endpoint.
        weight: Distance between the stations in meters (same value as distance).
        line: Name of the subway line the connection belongs to.
    """

    def __init__(self, source, dest, distance, line):
        self.source = source
        self.dest = dest
        self.weight = normalize_distance(distance)
        self.line = line

    @property
    def distance(self):
        """Distance in meters (alias of ``weight``)."""
        return self.weight

    def other(self, vertex):
        """Return the endpoint opposite to ``vertex``.

        Raises:
            ValueError: If ``vertex`` is not an endpoint of this edge.
        """
        if vertex == self.source:
            return self.dest
        if vertex == self.dest:
            return self.source
        raise ValueError(f"vertex {vertex} is not an endpoint of edge {self!r}")

    def __repr__(self):
        return f"Edge({self.source}, {self.dest}, {self.weight}, {self.line!r})"


class Graph:
    """Weighted undirected graph using adjacency lists.

    Station numbers (vertices) are assigned by the caller. The graph also keeps
    ``station_lines``, mapping each station name to the lines serving it.
    """

    def __init__(self):
        self._adj = {}
        self._edges = []
        self.station_lines = {}

    def add_vertex(self, vertex):
        """Register a vertex if it is not already present."""
        self._adj.setdefault(vertex, [])

    def has_vertex(self, vertex):
        """Return True if the vertex exists in the graph."""
        return vertex in self._adj

    def set_station_lines(self, station_name, lines):
        """Set the (de-duplicated, order-preserving) list of lines for a station."""
        self.station_lines[station_name] = list(dict.fromkeys(lines))

    def add_edge(self, edge):
        """Add an undirected edge to the graph, registering both endpoints."""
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
        """Return the list of all vertices."""
        return list(self._adj.keys())

    def edges(self):
        """Return the list of all edges (each undirected edge appears once)."""
        return list(self._edges)

    @property
    def num_vertices(self):
        return len(self._adj)

    @property
    def num_edges(self):
        return len(self._edges)
