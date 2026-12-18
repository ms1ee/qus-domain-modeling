"""Graph data structures for the subway network.

The graph is a weighted undirected graph stored as adjacency lists. Each
undirected edge is kept as two directed ``Edge`` objects (one per direction),
so that traversal algorithms can always read the outgoing edges of a node.
Station numbers are assigned by the caller (see ``subway_network``), not here.
"""


class Edge:
    """A weighted connection between two stations on a subway line.

    Attributes:
        source: Station number where the edge starts.
        dest: Station number where the edge ends.
        weight: Edge weight, equal to the distance in meters.
        line: Name of the subway line operating this connection.
    """

    __slots__ = ("source", "dest", "weight", "line")

    def __init__(self, source, dest, distance, line):
        self.source = source
        self.dest = dest
        self.weight = distance
        self.line = line

    @property
    def distance(self):
        """Distance in meters (alias of ``weight``)."""
        return self.weight

    def reversed(self):
        """Return a copy of this edge with source and destination swapped."""
        return Edge(self.dest, self.source, self.weight, self.line)

    def __repr__(self):
        return f"Edge({self.source!r}, {self.dest!r}, {self.weight!r}, {self.line!r})"


class Graph:
    """Weighted undirected graph with adjacency lists.

    Attributes:
        station_lines: Mapping of station name to the list of lines serving it.
    """

    def __init__(self):
        self._adj = {}
        self.station_lines = {}

    # ----- node management -------------------------------------------------

    def add_node(self, v):
        """Add node ``v`` to the graph if it is not already present."""
        if v not in self._adj:
            self._adj[v] = []

    def has_node(self, v):
        """Return True if node ``v`` exists in the graph."""
        return v in self._adj

    def nodes(self):
        """Return a list of all node identifiers."""
        return list(self._adj.keys())

    def num_nodes(self):
        """Return the number of nodes."""
        return len(self._adj)

    def num_edges(self):
        """Return the number of undirected edges."""
        return sum(len(edges) for edges in self._adj.values()) // 2

    def adjacent(self, v):
        """Return the outgoing edges of node ``v`` (oriented away from ``v``)."""
        return self._adj.get(v, [])

    # ----- station metadata ------------------------------------------------

    def set_station_lines(self, station_name, lines):
        """Store the list of lines serving a station (replaces any previous value)."""
        self.station_lines[station_name] = list(lines)

    def get_station_lines(self, station_name):
        """Return a copy of the line list for a station (empty if unknown)."""
        return list(self.station_lines.get(station_name, []))

    # ----- edge management -------------------------------------------------

    def _find_edges(self, u, v, line=None):
        """Return outgoing edges from ``u`` to ``v``, optionally filtered by line."""
        return [
            e for e in self._adj.get(u, [])
            if e.dest == v and (line is None or e.line == line)
        ]

    def get_edges_between(self, u, v):
        """Return all edges between ``u`` and ``v`` oriented from ``u``."""
        return self._find_edges(u, v)

    def add_edge(self, edge):
        """Add an undirected edge.

        If an edge between the same two nodes on the same line already exists,
        its distance is updated instead of creating a parallel edge.

        Args:
            edge: An ``Edge`` whose source and dest are station numbers.

        Raises:
            ValueError: For self-loops or negative weights.
        """
        if edge.source == edge.dest:
            raise ValueError("self-loops are not allowed in the subway graph")
        if edge.weight < 0:
            raise ValueError("edge weight must be non-negative")
        self.add_node(edge.source)
        self.add_node(edge.dest)
        if self._find_edges(edge.source, edge.dest, edge.line):
            self.update_edge_distance(edge.source, edge.dest, edge.weight, edge.line)
            return
        self._adj[edge.source].append(Edge(edge.source, edge.dest, edge.weight, edge.line))
        self._adj[edge.dest].append(Edge(edge.dest, edge.source, edge.weight, edge.line))

    def update_edge_distance(self, u, v, distance, line=None):
        """Update the weight of the edge(s) between ``u`` and ``v`` in both directions.

        Args:
            u: First station number.
            v: Second station number.
            distance: New distance in meters.
            line: Optional line name; if given only that line's edge is updated.

        Returns:
            int: Number of undirected edges updated.
        """
        count = 0
        for edge in self._find_edges(u, v, line):
            edge.weight = distance
            count += 1
        for edge in self._find_edges(v, u, line):
            edge.weight = distance
        return count

    def edges(self):
        """Return each undirected edge exactly once (oriented from lower to higher node)."""
        result = []
        for u, edge_list in self._adj.items():
            for edge in edge_list:
                if u < edge.dest:
                    result.append(Edge(u, edge.dest, edge.weight, edge.line))
        return result
