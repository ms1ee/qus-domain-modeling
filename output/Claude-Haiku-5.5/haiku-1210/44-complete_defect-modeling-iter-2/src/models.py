"""Graph data structures used to model the subway network.

Station numbers (vertices) are assigned by the caller; the graph only stores
adjacency information and per-station line affiliations.
"""


class Edge:
    """An undirected weighted connection between two stations.

    Attributes:
        source: Station number of one endpoint.
        dest: Station number of the other endpoint.
        distance: Physical distance in meters.
        line: Name of the subway line this connection belongs to.
        weight: Edge weight used by path search (equal to distance).
    """

    def __init__(self, source, dest, distance, line):
        self.source = source
        self.dest = dest
        self.distance = distance
        self.line = line
        self.weight = distance

    def other(self, vertex):
        """Return the endpoint opposite to ``vertex``.

        Raises:
            ValueError: If ``vertex`` is not an endpoint of this edge.
        """
        if vertex == self.source:
            return self.dest
        if vertex == self.dest:
            return self.source
        raise ValueError(f"Vertex {vertex} is not an endpoint of {self!r}")

    def __repr__(self):
        return f"Edge({self.source!r}, {self.dest!r}, {self.distance!r}, {self.line!r})"


class Graph:
    """Weighted undirected graph represented with adjacency lists.

    Attributes:
        station_lines: dict mapping station name -> list of line names.
    """

    def __init__(self):
        self._adjacency = {}
        self._edges = []
        self.station_lines = {}

    def add_vertex(self, vertex):
        """Add a vertex (station number) if it does not exist yet."""
        self._adjacency.setdefault(vertex, [])

    def has_vertex(self, vertex):
        """Return True if the vertex exists in the graph."""
        return vertex in self._adjacency

    def set_station_lines(self, station_name, lines):
        """Set the (de-duplicated, order-preserving) lines of a station."""
        unique = []
        for line in lines:
            if line not in unique:
                unique.append(line)
        self.station_lines[station_name] = unique

    def add_edge(self, edge):
        """Add an undirected edge, registering both endpoints as vertices."""
        self.add_vertex(edge.source)
        self.add_vertex(edge.dest)
        self._adjacency[edge.source].append(edge)
        if edge.dest != edge.source:
            self._adjacency[edge.dest].append(edge)
        self._edges.append(edge)

    def adjacent(self, vertex):
        """Return the list of edges incident to ``vertex``."""
        return self._adjacency.get(vertex, [])

    def vertices(self):
        """Return a list of all vertex numbers."""
        return list(self._adjacency)

    def edges(self):
        """Return a list of all edges (each undirected edge appears once)."""
        return list(self._edges)

    @property
    def vertex_count(self):
        return len(self._adjacency)

    @property
    def edge_count(self):
        return len(self._edges)
