"""Graph data structures used to model the subway network."""


class Edge:
    """A weighted, line-tagged connection between two stations.

    Attributes:
        source: Station number of one endpoint.
        dest: Station number of the other endpoint.
        distance: Physical distance in meters.
        line: Name of the subway line operating this connection.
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
        """Edge weight used by shortest-path algorithms (equal to the distance in meters)."""
        return self.distance

    def other(self, node):
        """Return the endpoint of this edge that is not `node`.

        Raises:
            ValueError: If `node` is not an endpoint of this edge.
        """
        if node == self.source:
            return self.dest
        if node == self.dest:
            return self.source
        raise ValueError(f"Node {node} is not an endpoint of this edge")

    def __repr__(self):
        return (f"Edge({self.source!r}, {self.dest!r}, "
                f"distance={self.distance!r}, line={self.line!r})")


class Graph:
    """Weighted undirected graph implemented with adjacency lists.

    Station numbers (nodes) are assigned by the caller. The graph additionally
    keeps a mapping from station names to the lines serving them.

    Attributes:
        station_lines: dict mapping station name -> list of line names.
    """

    def __init__(self):
        self._adj = {}
        self._edges = []
        self.station_lines = {}

    def add_node(self, node):
        """Ensure that `node` exists in the graph."""
        self._adj.setdefault(node, [])

    def has_node(self, node) -> bool:
        """Return True if `node` is present in the graph."""
        return node in self._adj

    def set_station_lines(self, station_name, lines):
        """Record the lines that serve a station."""
        self.station_lines[station_name] = list(lines)

    def add_edge(self, edge):
        """Add an undirected edge, creating missing endpoint nodes automatically."""
        self.add_node(edge.source)
        self.add_node(edge.dest)
        self._adj[edge.source].append(edge)
        if edge.dest != edge.source:
            self._adj[edge.dest].append(edge)
        self._edges.append(edge)

    def adj(self, node):
        """Return the list of edges incident to `node` (empty list if unknown)."""
        return self._adj.get(node, [])

    def nodes(self):
        """Return a list of all node identifiers."""
        return list(self._adj)

    def edges(self):
        """Return a list of all unique edges."""
        return list(self._edges)

    @property
    def num_nodes(self) -> int:
        return len(self._adj)

    @property
    def num_edges(self) -> int:
        return len(self._edges)
