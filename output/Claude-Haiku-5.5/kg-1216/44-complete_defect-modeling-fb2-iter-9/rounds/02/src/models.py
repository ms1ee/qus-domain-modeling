"""Core graph data model: edges, weighted undirected graph and station records."""


class Station:
    """A subway station identified by a numeric id and an official name."""

    def __init__(self, station_id, name, lines=None):
        """Create a station.

        Args:
            station_id: Numeric identifier assigned by the network builder.
            name: Official station name.
            lines: Iterable of line names serving this station.
        """
        self.station_id = station_id
        self.name = name
        self.lines = list(lines or [])

    @property
    def is_transfer_station(self):
        """True when the station is served by more than one line."""
        return len(self.lines) > 1

    def __repr__(self):
        return f"Station(id={self.station_id}, name={self.name!r}, lines={self.lines!r})"


class Edge:
    """A weighted, undirected connection between two stations on one line.

    Attributes:
        source: Station number of one endpoint.
        dest: Station number of the other endpoint.
        distance: Actual distance in meters.
        line: Name of the subway line this connection belongs to.
    """

    __slots__ = ("source", "dest", "distance", "line")

    def __init__(self, source, dest, distance, line):
        """Create an edge.

        Raises:
            ValueError: If the distance is negative.
        """
        if distance < 0:
            raise ValueError("edge distance must be non-negative")
        self.source = source
        self.dest = dest
        self.distance = distance
        self.line = line

    @property
    def weight(self):
        """Edge weight used by shortest-path algorithms (equal to the distance in meters)."""
        return self.distance

    def other(self, vertex):
        """Return the endpoint opposite to ``vertex``.

        Raises:
            ValueError: If ``vertex`` is not an endpoint of this edge.
        """
        if vertex == self.source:
            return self.dest
        if vertex == self.dest:
            return self.source
        raise ValueError(f"vertex {vertex!r} is not an endpoint of this edge")

    def __repr__(self):
        return f"Edge({self.source}, {self.dest}, {self.distance}m, {self.line!r})"


class Graph:
    """Weighted undirected graph stored as adjacency lists.

    Vertices are station numbers chosen by the caller. The graph also keeps a
    mapping from station names to the lines serving them (``station_lines``).
    """

    def __init__(self):
        self._adjacency = {}
        self._edges = []
        self.station_lines = {}

    def set_station_lines(self, station_name, lines):
        """Record the lines serving a station (by station name)."""
        self.station_lines[station_name] = list(lines)

    def add_vertex(self, vertex):
        """Add a vertex with an empty adjacency list if it does not exist yet."""
        self._adjacency.setdefault(vertex, [])

    def has_vertex(self, vertex):
        """Return True if the vertex exists in the graph."""
        return vertex in self._adjacency

    def add_edge(self, edge):
        """Add an undirected edge, creating its endpoints if needed.

        Raises:
            TypeError: If ``edge`` is not an ``Edge``.
            ValueError: If the edge is a self-loop.
        """
        if not isinstance(edge, Edge):
            raise TypeError("add_edge expects an Edge instance")
        if edge.source == edge.dest:
            raise ValueError("self-loop edges are not allowed")
        self.add_vertex(edge.source)
        self.add_vertex(edge.dest)
        self._adjacency[edge.source].append(edge)
        self._adjacency[edge.dest].append(edge)
        self._edges.append(edge)

    def adj(self, vertex):
        """Return the list of edges incident to ``vertex`` (empty if unknown)."""
        return self._adjacency.get(vertex, [])

    def vertices(self):
        """Return a list of all vertices."""
        return list(self._adjacency)

    def edges(self):
        """Return a list of all edges."""
        return list(self._edges)

    @property
    def node_count(self):
        """Number of vertices."""
        return len(self._adjacency)

    @property
    def edge_count(self):
        """Number of undirected edges."""
        return len(self._edges)
