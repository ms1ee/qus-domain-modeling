"""Core graph data structures: undirected weighted graph of subway stations."""


class Edge:
    """A weighted undirected connection between two stations.

    Attributes:
        source: Station number of one endpoint.
        dest: Station number of the other endpoint.
        distance: Physical distance in meters (also used as the edge weight).
        line: Name of the subway line this connection belongs to.
    """

    def __init__(self, source, dest, distance, line):
        self.source = source
        self.dest = dest
        self.distance = distance
        self.line = line

    @property
    def weight(self):
        """Edge weight used by path algorithms (equal to the distance in meters)."""
        return self.distance

    def other(self, node):
        """Return the endpoint of this edge that is not ``node``.

        Raises:
            ValueError: If ``node`` is not an endpoint of this edge.
        """
        if node == self.source:
            return self.dest
        if node == self.dest:
            return self.source
        raise ValueError(f"Node {node} is not an endpoint of this edge")

    def __repr__(self):
        return f"Edge({self.source}, {self.dest}, {self.distance}, {self.line!r})"


class Graph:
    """Weighted undirected graph using adjacency lists.

    Station numbers are assigned by the caller. The graph also keeps the
    mapping ``station_lines`` from station name to the list of lines it serves.
    """

    def __init__(self):
        self._adj = {}          # node number -> list of incident Edge objects
        self._edges = []        # all edges, each stored once
        self.station_lines = {} # station name -> list of line names

    def add_node(self, node):
        """Ensure a node exists in the graph."""
        self._adj.setdefault(node, [])

    def has_node(self, node):
        """Return True if the node exists in the graph."""
        return node in self._adj

    def nodes(self):
        """Return a list of all node numbers."""
        return list(self._adj)

    def add_edge(self, edge):
        """Add an undirected edge; it is visible from both endpoints.

        Raises:
            ValueError: If the edge is a self-loop.
        """
        if edge.source == edge.dest:
            raise ValueError("Self-loop edges are not allowed")
        self.add_node(edge.source)
        self.add_node(edge.dest)
        self._adj[edge.source].append(edge)
        self._adj[edge.dest].append(edge)
        self._edges.append(edge)

    def neighbors(self, node):
        """Return the list of edges incident to ``node`` (empty if unknown)."""
        return self._adj.get(node, [])

    def edges(self):
        """Return a list of all edges (each undirected edge appears once)."""
        return list(self._edges)

    def find_edge(self, u, v):
        """Return the edge between nodes ``u`` and ``v``, or None if absent."""
        for edge in self._adj.get(u, []):
            if edge.other(u) == v:
                return edge
        return None

    def set_station_lines(self, station_name, lines):
        """Set the lines served by a station (by name)."""
        self.station_lines[station_name] = list(lines)

    @property
    def node_count(self):
        """Number of nodes (stations) in the graph."""
        return len(self._adj)

    @property
    def edge_count(self):
        """Number of undirected edges (connections) in the graph."""
        return len(self._edges)
