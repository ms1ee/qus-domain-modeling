"""Core graph data structures: weighted undirected graph and edges.

Station numbers (vertices) are assigned by the caller (see network.py);
the Graph itself only stores numbers and edges.
"""


class Edge:
    """A weighted, undirected connection between two stations on one line.

    Attributes:
        source: Station number of one endpoint.
        dest: Station number of the other endpoint.
        distance: Actual distance between the stations in meters.
        weight: Edge weight used by shortest-path search (equals distance).
        line: Name of the subway line this connection belongs to.
    """

    __slots__ = ("source", "dest", "distance", "weight", "line")

    def __init__(self, source, dest, distance, line):
        self.source = source
        self.dest = dest
        self.distance = distance
        self.weight = distance
        self.line = line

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
        return (f"Edge({self.source!r}, {self.dest!r}, "
                f"distance={self.distance!r}, line={self.line!r})")


class Graph:
    """Weighted undirected graph stored as adjacency lists.

    Attributes:
        station_lines: Mapping from station name to the list of line names
            that serve the station (metadata, keyed by station name).
    """

    def __init__(self):
        self._adj = {}
        self._edges = []
        self.station_lines = {}

    # ----- vertex management -------------------------------------------------
    def add_vertex(self, vertex):
        """Add a vertex if it does not exist yet."""
        self._adj.setdefault(vertex, [])

    def has_vertex(self, vertex) -> bool:
        """Return True if the vertex exists in the graph."""
        return vertex in self._adj

    def vertices(self) -> list:
        """Return a list of all vertices."""
        return list(self._adj.keys())

    @property
    def num_vertices(self) -> int:
        return len(self._adj)

    # ----- edge management ---------------------------------------------------
    def add_edge(self, edge: Edge):
        """Add an undirected edge; both endpoints are created if missing.

        Raises:
            ValueError: For self-loops or negative weights.
        """
        if edge.source == edge.dest:
            raise ValueError("self-loop edges are not allowed")
        if edge.weight < 0:
            raise ValueError("edge weight must be non-negative")
        self.add_vertex(edge.source)
        self.add_vertex(edge.dest)
        self._adj[edge.source].append(edge)
        self._adj[edge.dest].append(edge)
        self._edges.append(edge)

    def adj(self, vertex) -> list:
        """Return the list of edges incident to ``vertex``.

        Raises:
            KeyError: If the vertex does not exist.
        """
        return self._adj[vertex]

    def edges(self) -> list:
        """Return a list of all edges (each undirected edge appears once)."""
        return list(self._edges)

    @property
    def num_edges(self) -> int:
        return len(self._edges)

    def find_edges(self, a, b) -> list:
        """Return all edges joining vertices ``a`` and ``b`` (any line)."""
        if a not in self._adj:
            return []
        return [e for e in self._adj[a] if e.other(a) == b]

    # ----- station metadata --------------------------------------------------
    def set_station_lines(self, station_name, lines):
        """Record the lines that serve a station (keyed by station name)."""
        self.station_lines[station_name] = list(lines)

    def get_station_lines(self, station_name) -> list:
        """Return the lines serving a station (empty list if unknown)."""
        return list(self.station_lines.get(station_name, []))
