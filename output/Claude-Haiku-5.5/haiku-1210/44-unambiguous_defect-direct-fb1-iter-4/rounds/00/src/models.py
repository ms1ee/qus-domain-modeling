"""Graph data structures for the weighted undirected subway network."""


class Edge:
    """An undirected weighted edge between two station nodes.

    Attributes:
        source: station number of one endpoint.
        dest: station number of the other endpoint.
        distance: physical distance in meters (also used as the edge weight).
        line: name of the subway line this connection belongs to.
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

    def other_end(self, node):
        """Return the endpoint opposite to ``node``.

        Raises:
            ValueError: if ``node`` is not an endpoint of this edge.
        """
        if node == self.source:
            return self.dest
        if node == self.dest:
            return self.source
        raise ValueError(f"node {node!r} is not an endpoint of {self!r}")

    def __repr__(self):
        return f"Edge({self.source!r}, {self.dest!r}, {self.distance!r}, {self.line!r})"


class Graph:
    """Weighted undirected graph using adjacency lists.

    Station numbers (nodes) are assigned by the caller. The graph also keeps a
    mapping from station names to the lines that serve them.

    Attributes:
        station_lines: dict mapping station name -> list of line names.
    """

    def __init__(self):
        self._adj = {}
        self._edges = []
        self.station_lines = {}

    # ----- node management -------------------------------------------------
    def add_node(self, node):
        """Add a node if it does not already exist."""
        self._adj.setdefault(node, [])

    def has_node(self, node):
        """Return True if ``node`` is part of the graph."""
        return node in self._adj

    def nodes(self):
        """Return a list of all node identifiers."""
        return list(self._adj.keys())

    @property
    def num_nodes(self):
        """Number of nodes in the graph."""
        return len(self._adj)

    @property
    def num_edges(self):
        """Number of undirected edges in the graph."""
        return len(self._edges)

    # ----- station line management ----------------------------------------
    def set_station_lines(self, station_name, lines):
        """Set the (de-duplicated, order-preserving) list of lines for a station."""
        unique = []
        for line in lines:
            if line not in unique:
                unique.append(line)
        self.station_lines[station_name] = unique

    # ----- edge management -------------------------------------------------
    def add_edge(self, edge):
        """Add an undirected edge to the graph.

        Raises:
            TypeError: if ``edge`` is not an Edge.
            ValueError: for self-loops or negative weights.
        """
        if not isinstance(edge, Edge):
            raise TypeError("edge must be an Edge instance")
        if edge.source == edge.dest:
            raise ValueError("self-loop edges are not allowed")
        if edge.weight < 0:
            raise ValueError("edge weight must be non-negative")
        self.add_node(edge.source)
        self.add_node(edge.dest)
        self._adj[edge.source].append(edge)
        self._adj[edge.dest].append(edge)
        self._edges.append(edge)

    def adjacent_edges(self, node):
        """Return the edges incident to ``node`` (empty tuple for unknown nodes)."""
        return tuple(self._adj.get(node, ()))

    def neighbors(self, node):
        """Yield ``(neighbor_node, edge)`` pairs for every edge incident to ``node``."""
        for edge in self._adj.get(node, ()):
            yield edge.other_end(node), edge

    def edges(self):
        """Return a list of all edges."""
        return list(self._edges)
