"""Graph data model: a weighted undirected graph with adjacency lists.

Station numbers are integers assigned by the caller (see ``network.py``).
Each undirected connection is stored as two directed ``Edge`` objects, one in
the adjacency list of each endpoint.
"""


class Edge:
    """A directed edge between two stations.

    Attributes:
        source: Station number of the starting station.
        dest: Station number of the destination station.
        weight: Edge weight, equal to the physical distance in meters.
        line: Name of the subway line that serves this connection.
    """

    __slots__ = ("source", "dest", "weight", "line")

    def __init__(self, source, dest, distance, line):
        self.source = source
        self.dest = dest
        self.weight = distance
        self.line = line

    @property
    def distance(self):
        """Physical distance in meters (alias of ``weight``)."""
        return self.weight

    @distance.setter
    def distance(self, value):
        self.weight = value

    def other(self, vertex):
        """Return the endpoint of this edge that is not ``vertex``."""
        if vertex == self.source:
            return self.dest
        if vertex == self.dest:
            return self.source
        raise ValueError(f"vertex {vertex!r} is not an endpoint of this edge")

    def __repr__(self):
        return f"Edge({self.source!r}, {self.dest!r}, {self.weight!r}, {self.line!r})"


class Graph:
    """Weighted undirected graph.

    The graph stores adjacency lists keyed by station number and a mapping from
    station names to the lines serving them (``station_lines``).
    """

    def __init__(self):
        self._adj = {}           # station number -> list[Edge]
        self._edge_count = 0     # number of undirected edges
        self.station_lines = {}  # station name -> list[str]

    # ----- node management -------------------------------------------------
    def add_node(self, vertex):
        """Ensure ``vertex`` exists in the graph."""
        self._adj.setdefault(vertex, [])

    def has_node(self, vertex):
        """Return True if ``vertex`` exists in the graph."""
        return vertex in self._adj

    def nodes(self):
        """Return a list of all station numbers in the graph."""
        return list(self._adj)

    @property
    def num_nodes(self):
        """Number of stations (vertices)."""
        return len(self._adj)

    @property
    def num_edges(self):
        """Number of undirected edges."""
        return self._edge_count

    # ----- edge management -------------------------------------------------
    def add_edge(self, edge):
        """Add an undirected edge (stored in both adjacency lists).

        Args:
            edge: An ``Edge`` whose distance is a positive number.

        Raises:
            TypeError: If ``edge`` is not an ``Edge``.
            ValueError: If the distance is not positive.
        """
        if not isinstance(edge, Edge):
            raise TypeError("edge must be an Edge instance")
        if edge.weight <= 0:
            raise ValueError("edge distance must be positive")
        self.add_node(edge.source)
        self.add_node(edge.dest)
        self._adj[edge.source].append(edge)
        self._adj[edge.dest].append(Edge(edge.dest, edge.source, edge.weight, edge.line))
        self._edge_count += 1

    def adj(self, vertex):
        """Return the list of edges leaving ``vertex`` (empty if unknown)."""
        return self._adj.get(vertex, [])

    # ----- station metadata ------------------------------------------------
    def set_station_lines(self, station_name, lines):
        """Set the (de-duplicated, order-preserving) lines serving a station."""
        self.station_lines[station_name] = list(dict.fromkeys(lines))

    def get_station_lines(self, station_name):
        """Return a copy of the lines serving a station."""
        return list(self.station_lines.get(station_name, []))
