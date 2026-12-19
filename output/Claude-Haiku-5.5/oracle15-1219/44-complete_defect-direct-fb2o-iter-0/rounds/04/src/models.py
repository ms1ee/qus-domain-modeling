"""Graph data structures for the weighted, undirected subway network."""


class Edge:
    """A weighted connection between two stations on a subway line.

    Attributes:
        source: Station number of the origin of this directed view of the edge.
        dest: Station number of the destination.
        distance: Physical distance between the stations in meters.
        line: Name of the subway line the connection belongs to.
    """

    __slots__ = ("source", "dest", "distance", "line")

    def __init__(self, source, dest, distance, line):
        if distance < 0:
            raise ValueError("edge distance must be non-negative")
        self.source = source
        self.dest = dest
        self.distance = distance
        self.line = line

    @property
    def weight(self):
        """Edge weight used by shortest-path algorithms (equal to distance)."""
        return self.distance

    def other(self, vertex):
        """Return the endpoint of the edge opposite to ``vertex``."""
        if vertex == self.source:
            return self.dest
        if vertex == self.dest:
            return self.source
        raise ValueError(f"vertex {vertex!r} is not an endpoint of this edge")

    def reversed(self):
        """Return a copy of this edge with source and destination swapped."""
        return Edge(self.dest, self.source, self.distance, self.line)

    def __repr__(self):
        return f"Edge({self.source!r}, {self.dest!r}, {self.distance!r}, {self.line!r})"


class Graph:
    """Weighted undirected graph stored as adjacency lists.

    Station numbers are assigned by the caller. Every undirected edge is stored
    twice, once in each endpoint's adjacency list, with consistent orientation.

    Attributes:
        station_lines: Mapping from station name to the list of line names that
            serve the station.
    """

    def __init__(self):
        self._adj = {}
        self.station_lines = {}

    def add_vertex(self, vertex):
        """Add a vertex if it does not already exist."""
        self._adj.setdefault(vertex, [])

    def has_vertex(self, vertex):
        """Return True if the vertex exists in the graph."""
        return vertex in self._adj

    def vertices(self):
        """Return a list of all vertices."""
        return list(self._adj.keys())

    def set_station_lines(self, station_name, lines):
        """Record the lines that serve a station."""
        self.station_lines[station_name] = list(lines)

    def _find_directed(self, source, dest, line):
        for edge in self._adj.get(source, []):
            if edge.dest == dest and edge.line == line:
                return edge
        return None

    def add_edge(self, edge):
        """Add an undirected edge.

        If an edge between the same two stations on the same line already
        exists, its distance is updated instead of creating a duplicate.

        Raises:
            ValueError: If the edge is a self-loop.
        """
        if edge.source == edge.dest:
            raise ValueError("self-loops are not allowed in the subway graph")
        self.add_vertex(edge.source)
        self.add_vertex(edge.dest)

        if self._find_directed(edge.source, edge.dest, edge.line) is not None:
            self.update_edge_distance(edge.source, edge.dest, edge.distance, edge.line)
            return

        self._adj[edge.source].append(Edge(edge.source, edge.dest, edge.distance, edge.line))
        self._adj[edge.dest].append(Edge(edge.dest, edge.source, edge.distance, edge.line))

    def adjacent(self, vertex):
        """Return the adjacency list (list of directed Edge objects) of a vertex.

        The returned list must be treated as read-only.
        """
        return self._adj.get(vertex, [])

    def update_edge_distance(self, a, b, distance, line=None):
        """Update the distance of all edges between ``a`` and ``b``.

        Args:
            a: First station number.
            b: Second station number.
            distance: New distance in meters.
            line: Restrict the update to one line when given.

        Returns:
            int: Number of undirected edges updated.
        """
        if distance < 0:
            raise ValueError("edge distance must be non-negative")
        updated = 0
        for edge in self._adj.get(a, []):
            if edge.dest == b and (line is None or edge.line == line):
                edge.distance = distance
                updated += 1
        for edge in self._adj.get(b, []):
            if edge.dest == a and (line is None or edge.line == line):
                edge.distance = distance
        return updated

    def remove_edge(self, a, b, line=None):
        """Remove all edges between ``a`` and ``b`` (optionally on one line).

        Returns:
            int: Number of undirected edges removed.
        """
        removed = 0
        for edge in list(self._adj.get(a, [])):
            if edge.dest == b and (line is None or edge.line == line):
                removed += 1
        self._adj[a] = [e for e in self._adj.get(a, [])
                        if not (e.dest == b and (line is None or e.line == line))]
        self._adj[b] = [e for e in self._adj.get(b, [])
                        if not (e.dest == a and (line is None or e.line == line))]
        return removed

    def num_vertices(self):
        """Return the number of vertices."""
        return len(self._adj)

    def num_edges(self):
        """Return the number of undirected edges."""
        return sum(len(edges) for edges in self._adj.values()) // 2

    def __contains__(self, vertex):
        return vertex in self._adj
