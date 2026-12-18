"""Graph data structures used to model the subway network.

The graph is a weighted undirected graph stored with adjacency lists. Adding an
Edge(source, dest, ...) stores it in both directions, so the connection can be
traversed from either station. Station numbers are assigned by the caller (see
network.SubwayNetwork).
"""


class Edge:
    """A weighted connection between two stations.

    Attributes:
        source: Station number of one endpoint.
        dest: Station number of the other endpoint.
        distance: Distance between the stations in meters.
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
        """Edge weight used by the shortest-path algorithm (meters)."""
        return self.distance

    def __repr__(self):
        return (
            f"Edge(source={self.source!r}, dest={self.dest!r}, "
            f"distance={self.distance!r}, line={self.line!r})"
        )


class Graph:
    """Weighted undirected graph with adjacency lists.

    Every added edge is stored in both adjacency lists. The line affiliation of
    every station name is kept in ``station_lines``.
    """

    def __init__(self):
        self._adj = {}  # station number -> list[Edge] (outgoing view)
        self.station_lines = {}  # station name -> list[str]

    # ------------------------------------------------------------------ vertices
    def add_vertex(self, vertex):
        """Ensure the vertex exists in the graph."""
        self._adj.setdefault(vertex, [])

    def has_vertex(self, vertex):
        """Return True if the vertex exists in the graph."""
        return vertex in self._adj

    def vertices(self):
        """Return the list of all vertices (station numbers)."""
        return list(self._adj.keys())

    def num_vertices(self):
        """Return the number of vertices."""
        return len(self._adj)

    # --------------------------------------------------------------------- edges
    def add_edge(self, edge):
        """Add an undirected edge, creating its endpoints if necessary.

        The edge is traversable from source to dest and from dest to source.

        Raises:
            TypeError: If ``edge`` is not an Edge instance.
            ValueError: If the edge has a negative weight.
        """
        if not isinstance(edge, Edge):
            raise TypeError("add_edge expects an Edge instance")
        if edge.weight < 0:
            raise ValueError("Edge weight (distance) must not be negative")
        self.add_vertex(edge.source)
        self.add_vertex(edge.dest)
        self._adj[edge.source].append(edge)
        if edge.source != edge.dest:
            self._adj[edge.dest].append(Edge(edge.dest, edge.source, edge.distance, edge.line))

    def adjacent(self, vertex):
        """Return the edges incident to a vertex, oriented away from it (empty if unknown)."""
        return self._adj.get(vertex, ())

    def edges(self):
        """Iterate over every directed view of the edges."""
        for edge_list in self._adj.values():
            yield from edge_list

    def num_edges(self):
        """Return the number of undirected edges."""
        total = sum(len(edge_list) for edge_list in self._adj.values())
        loops = sum(
            1
            for vertex, edge_list in self._adj.items()
            for edge in edge_list
            if edge.dest == vertex
        )
        return (total + loops) // 2

    def find_edges(self, source, dest, line=None):
        """Return the edges from ``source`` to ``dest`` (optionally on ``line``)."""
        return [
            edge
            for edge in self._adj.get(source, ())
            if edge.dest == dest and (line is None or edge.line == line)
        ]

    def update_distance(self, source, dest, distance, line=None):
        """Update the distance of matching edges in both directions.

        Returns:
            int: Number of edges (source -> dest) updated.
        """
        matches = self.find_edges(source, dest, line)
        for edge in matches:
            edge.distance = distance
        for edge in self.find_edges(dest, source, line):
            edge.distance = distance
        return len(matches)

    def remove_edges(self, source, dest, line=None):
        """Remove matching edges in both directions.

        Returns:
            int: Number of edges (source -> dest) removed.
        """
        matches = self.find_edges(source, dest, line)
        reverse = self.find_edges(dest, source, line)
        if matches:
            self._adj[source] = [edge for edge in self._adj[source] if edge not in matches]
        if reverse:
            self._adj[dest] = [edge for edge in self._adj[dest] if edge not in reverse]
        return len(matches)

    # ----------------------------------------------------------- station lines
    def set_station_lines(self, station_name, lines):
        """Set the line affiliation of a station (duplicates removed, order kept)."""
        self.station_lines[station_name] = list(dict.fromkeys(str(line) for line in lines))

    def get_station_lines(self, station_name):
        """Return a copy of the lines a station belongs to."""
        return list(self.station_lines.get(station_name, []))
