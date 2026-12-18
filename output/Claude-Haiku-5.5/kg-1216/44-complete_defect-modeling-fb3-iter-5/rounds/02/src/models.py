"""Core graph data structures: weighted undirected graph and edges."""


class Edge:
    """A weighted, line-tagged connection between two stations.

    Attributes:
        source: Station number of one endpoint.
        dest: Station number of the other endpoint.
        distance: Physical distance between the stations in meters.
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
        """Edge weight used by shortest path computation (equals distance in meters)."""
        return self.distance

    def other(self, node):
        """Return the endpoint of this edge that is opposite to ``node``.

        Raises:
            ValueError: If ``node`` is not an endpoint of this edge.
        """
        if node == self.source:
            return self.dest
        if node == self.dest:
            return self.source
        raise ValueError(f"node {node} is not an endpoint of edge {self!r}")

    def __repr__(self):
        return (f"Edge({self.source!r}, {self.dest!r}, "
                f"{self.distance!r}, {self.line!r})")


class Graph:
    """Weighted undirected graph stored as adjacency lists.

    Station numbers (nodes) are assigned by the caller. The graph also keeps
    a mapping from station names to the lines serving them.

    Attributes:
        station_lines: dict mapping station name -> list of line names.
    """

    def __init__(self):
        self._adj = {}          # node -> list[Edge]
        self._edges = []        # all edges, each stored once
        self.station_lines = {}  # station name -> list[str]

    # ----- node management -------------------------------------------------
    def add_node(self, node):
        """Ensure ``node`` exists in the graph."""
        self._adj.setdefault(node, [])

    def has_node(self, node):
        """Return True if ``node`` is a node of the graph."""
        return node in self._adj

    def nodes(self):
        """Return a list of all node numbers."""
        return list(self._adj)

    @property
    def node_count(self):
        """Number of nodes (stations) in the graph."""
        return len(self._adj)

    # ----- station metadata ------------------------------------------------
    def set_station_lines(self, station_name, lines):
        """Record the lines serving a station (replaces any previous value)."""
        self.station_lines[station_name] = list(lines)

    # ----- edge management -------------------------------------------------
    def add_edge(self, edge):
        """Add an undirected edge to the graph.

        Raises:
            ValueError: If the edge is a self-loop.
        """
        if edge.source == edge.dest:
            raise ValueError("self-loop edges are not allowed")
        self.add_node(edge.source)
        self.add_node(edge.dest)
        self._adj[edge.source].append(edge)
        self._adj[edge.dest].append(edge)
        self._edges.append(edge)

    def adjacent(self, node):
        """Return the list of edges incident to ``node`` (empty if unknown)."""
        return self._adj.get(node, [])

    def edges(self):
        """Return a list of all edges (each undirected edge appears once)."""
        return list(self._edges)

    @property
    def edge_count(self):
        """Number of undirected edges in the graph."""
        return len(self._edges)
