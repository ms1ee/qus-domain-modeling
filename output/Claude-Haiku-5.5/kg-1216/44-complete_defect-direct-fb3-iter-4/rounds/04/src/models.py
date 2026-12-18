"""Graph data model for the Beijing Subway network.

Stations are identified by integer station numbers. The caller (see
``data_loader.build_network``) assigns the numbers; ``Graph`` never does.
The graph is an undirected weighted graph stored as adjacency lists.
"""


class Edge:
    """An undirected weighted edge between two station numbers.

    Attributes:
        source: Station number of one endpoint.
        dest: Station number of the other endpoint.
        distance: Physical distance between the stations in meters.
        line: Name of the subway line this track segment belongs to.
    """

    __slots__ = ("source", "dest", "distance", "line")

    def __init__(self, source, dest, distance, line):
        self.source = source
        self.dest = dest
        self.distance = distance
        self.line = line

    @property
    def weight(self):
        """Edge weight used by shortest-path algorithms (equals distance in meters)."""
        return self.distance

    def other(self, vertex):
        """Return the endpoint of this edge that is not ``vertex``.

        Raises:
            ValueError: If ``vertex`` is not an endpoint of this edge.
        """
        if vertex == self.source:
            return self.dest
        if vertex == self.dest:
            return self.source
        raise ValueError(f"Vertex {vertex!r} is not an endpoint of {self!r}")

    def __repr__(self):
        return f"Edge({self.source!r}, {self.dest!r}, {self.distance!r}, {self.line!r})"


class Graph:
    """Weighted undirected graph with adjacency lists.

    Attributes:
        station_lines: Mapping of station name to the list of line names that
            serve the station. Transfer stations have more than one line.
    """

    def __init__(self):
        self._adjacency = {}   # vertex -> list[Edge]
        self._edges = []       # every edge, once
        self.station_lines = {}

    def add_vertex(self, vertex):
        """Add a vertex if it does not exist yet."""
        self._adjacency.setdefault(vertex, [])

    def has_vertex(self, vertex):
        """Return True if ``vertex`` is part of the graph."""
        return vertex in self._adjacency

    def set_station_lines(self, station_name, lines):
        """Record the lines serving a station (replaces previous value)."""
        self.station_lines[station_name] = list(lines)

    def add_edge(self, edge):
        """Add an undirected edge to the graph.

        Raises:
            TypeError: If ``edge`` is not an ``Edge``.
            ValueError: If the edge is a self-loop or has a negative weight.
        """
        if not isinstance(edge, Edge):
            raise TypeError("add_edge expects an Edge instance")
        if edge.source == edge.dest:
            raise ValueError(f"Self-loops are not allowed: {edge!r}")
        if edge.weight < 0:
            raise ValueError(f"Edge weight must be non-negative: {edge!r}")
        self.add_vertex(edge.source)
        self.add_vertex(edge.dest)
        self._adjacency[edge.source].append(edge)
        self._adjacency[edge.dest].append(edge)
        self._edges.append(edge)

    def adjacent(self, vertex):
        """Return the list of edges incident to ``vertex`` (do not mutate)."""
        return self._adjacency.get(vertex, [])

    def find_edges(self, source, dest):
        """Return all edges joining ``source`` and ``dest`` (any direction)."""
        return [e for e in self.adjacent(source) if e.other(source) == dest]

    def vertices(self):
        """Return the list of all vertices."""
        return list(self._adjacency.keys())

    def edges(self):
        """Return the list of all edges."""
        return list(self._edges)

    def num_vertices(self):
        """Return the number of vertices."""
        return len(self._adjacency)

    def num_edges(self):
        """Return the number of edges."""
        return len(self._edges)
