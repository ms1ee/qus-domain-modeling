"""Graph data structures used to model the subway network.

Station numbers (vertices) are assigned by the caller, not by ``Graph``.
The graph is an undirected weighted graph stored as adjacency lists.
"""


class Edge:
    """An undirected weighted connection between two stations.

    Attributes:
        source: Station number of one endpoint.
        dest: Station number of the other endpoint.
        distance: Physical distance between the stations in meters.
        line: Name of the subway line operating this connection.
    """

    __slots__ = ("source", "dest", "distance", "line")

    def __init__(self, source, dest, distance, line):
        if isinstance(distance, bool) or not isinstance(distance, (int, float)):
            raise TypeError("edge distance must be a number")
        if distance < 0:
            raise ValueError("edge distance must not be negative")
        self.source = source
        self.dest = dest
        self.distance = distance
        self.line = line

    @property
    def weight(self):
        """Edge weight used by shortest-path algorithms (equals the distance)."""
        return self.distance

    def other(self, vertex):
        """Return the endpoint of this edge opposite to ``vertex``.

        Raises:
            ValueError: If ``vertex`` is not an endpoint of this edge.
        """
        if vertex == self.source:
            return self.dest
        if vertex == self.dest:
            return self.source
        raise ValueError(f"vertex {vertex!r} is not an endpoint of {self!r}")

    def __repr__(self):
        return f"Edge({self.source!r}, {self.dest!r}, {self.distance!r}, {self.line!r})"


class Graph:
    """Weighted undirected graph represented with adjacency lists.

    Attributes:
        station_lines: Mapping of station name to the list of line names that
            serve the station (used for transfer-station handling).
    """

    def __init__(self):
        self._adjacency = {}
        self._edges = []
        self.station_lines = {}

    def add_vertex(self, vertex):
        """Add a vertex if it does not already exist."""
        self._adjacency.setdefault(vertex, [])

    def has_vertex(self, vertex):
        """Return True if ``vertex`` is part of the graph."""
        return vertex in self._adjacency

    def vertices(self):
        """Return a list of all vertices."""
        return list(self._adjacency.keys())

    def num_vertices(self):
        """Return the number of vertices."""
        return len(self._adjacency)

    def num_edges(self):
        """Return the number of edges."""
        return len(self._edges)

    def edges(self):
        """Return a copy of the list of all edges."""
        return list(self._edges)

    def set_station_lines(self, station_name, lines):
        """Record the lines serving a station, merging with existing entries.

        Args:
            station_name: Official station name.
            lines: A list of line names (a single string is also accepted).
        """
        if isinstance(lines, str):
            lines = [lines]
        bucket = self.station_lines.setdefault(station_name, [])
        for line in lines:
            if line not in bucket:
                bucket.append(line)

    def add_edge(self, edge):
        """Add an undirected edge, registering both endpoints as vertices.

        Raises:
            TypeError: If ``edge`` is not an ``Edge`` instance.
        """
        if not isinstance(edge, Edge):
            raise TypeError("add_edge expects an Edge instance")
        self.add_vertex(edge.source)
        self.add_vertex(edge.dest)
        self._adjacency[edge.source].append(edge)
        if edge.dest != edge.source:
            self._adjacency[edge.dest].append(edge)
        self._edges.append(edge)

    def adjacent(self, vertex):
        """Return the edges incident to ``vertex``.

        The returned list is shared with the graph and must not be modified.
        """
        return self._adjacency.get(vertex, [])
