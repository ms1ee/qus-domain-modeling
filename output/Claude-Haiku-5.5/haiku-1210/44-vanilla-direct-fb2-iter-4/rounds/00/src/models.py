"""Graph data structures for the subway network.

The graph is a weighted undirected graph. Nodes are station numbers, which
are assigned by the caller (see network.SubwayNetwork). Station names and the
lines each station belongs to are stored alongside the adjacency lists.
"""


class Edge:
    """An undirected edge between two stations.

    Attributes:
        source: Station number of one endpoint.
        dest: Station number of the other endpoint.
        distance: Physical distance between the stations in meters.
        line: Name of the subway line this connection belongs to.
    """

    __slots__ = ("source", "dest", "distance", "line")

    def __init__(self, source, dest, distance, line):
        self.source = source
        self.dest = dest
        self.distance = distance
        self.line = line

    @property
    def weight(self):
        """Edge weight used by shortest-path search (the distance in meters)."""
        return self.distance

    def other(self, node):
        """Return the endpoint of this edge opposite to ``node``."""
        if node == self.source:
            return self.dest
        if node == self.dest:
            return self.source
        raise ValueError(f"node {node} is not an endpoint of this edge")

    def __repr__(self):
        return (f"Edge({self.source!r}, {self.dest!r}, "
                f"distance={self.distance!r}, line={self.line!r})")


class Graph:
    """Weighted undirected graph with adjacency lists.

    Attributes:
        station_lines: dict mapping station name -> list of line names.
    """

    def __init__(self):
        self._adj = {}          # node number -> list[Edge]
        self._edges = []        # all edges, in insertion order
        self.station_lines = {}  # station name -> list[str]

    def add_node(self, node):
        """Ensure that ``node`` exists in the graph."""
        self._adj.setdefault(node, [])

    def set_station_lines(self, station_name, lines):
        """Record the lines serving a station (keyed by station name)."""
        self.station_lines[station_name] = list(lines)

    def add_edge(self, edge):
        """Add an undirected edge, registering both endpoints as nodes.

        Raises:
            ValueError: If the edge has a negative distance.
        """
        if edge.distance < 0:
            raise ValueError("edge distance must be non-negative")
        self.add_node(edge.source)
        self.add_node(edge.dest)
        self._adj[edge.source].append(edge)
        if edge.dest != edge.source:
            self._adj[edge.dest].append(edge)
        self._edges.append(edge)

    def adjacent(self, node):
        """Return the list of edges incident to ``node`` (empty if unknown)."""
        return self._adj.get(node, [])

    def has_node(self, node):
        """Return True if ``node`` is part of the graph."""
        return node in self._adj

    def nodes(self):
        """Return the list of node numbers."""
        return list(self._adj.keys())

    def edges(self):
        """Return all edges of the graph."""
        return list(self._edges)

    def num_nodes(self):
        """Number of nodes (stations)."""
        return len(self._adj)

    def num_edges(self):
        """Number of undirected edges (connections)."""
        return len(self._edges)
