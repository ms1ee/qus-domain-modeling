"""Graph data structures used to model the subway network.

The graph is a weighted undirected graph. Vertices are integer station
numbers, which are assigned by the caller (see network.SubwayNetwork).
"""


class Edge:
    """An undirected weighted edge between two stations.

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
        """Edge weight used by shortest-path algorithms (the distance in meters)."""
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
        raise ValueError(f"vertex {vertex} is not incident to edge {self!r}")

    def __repr__(self):
        return (f"Edge({self.source!r}, {self.dest!r}, "
                f"{self.distance!r}, {self.line!r})")


class Graph:
    """Weighted undirected graph with adjacency lists.

    Besides the topology, the graph keeps ``station_lines``, a mapping from
    station name to the list of subway lines serving that station.
    """

    def __init__(self):
        self._adj = {}        # vertex -> list[Edge]
        self._edges = []      # every edge exactly once
        self.station_lines = {}  # station name -> list[str]

    # ----- vertex management -------------------------------------------
    def add_node(self, vertex):
        """Add a vertex if it does not exist yet."""
        if vertex not in self._adj:
            self._adj[vertex] = []

    def has_node(self, vertex):
        """Return True if the vertex exists in the graph."""
        return vertex in self._adj

    def __contains__(self, vertex):
        return self.has_node(vertex)

    def nodes(self):
        """Return a list of all vertices."""
        return list(self._adj.keys())

    @property
    def num_nodes(self):
        """Number of vertices."""
        return len(self._adj)

    @property
    def num_edges(self):
        """Number of undirected edges."""
        return len(self._edges)

    # ----- edge management ---------------------------------------------
    def add_edge(self, edge):
        """Add an undirected edge, registering both endpoints as vertices.

        Raises:
            TypeError: If ``edge`` is not an Edge instance.
        """
        if not isinstance(edge, Edge):
            raise TypeError("add_edge expects an Edge instance")
        self.add_node(edge.source)
        self.add_node(edge.dest)
        self._adj[edge.source].append(edge)
        if edge.dest != edge.source:
            self._adj[edge.dest].append(edge)
        self._edges.append(edge)

    def adj(self, vertex):
        """Return the list of edges incident to ``vertex`` (empty if unknown)."""
        return self._adj.get(vertex, [])

    def degree(self, vertex):
        """Return the number of edges incident to ``vertex``."""
        return len(self.adj(vertex))

    def edges(self):
        """Return a list of all undirected edges (each listed once)."""
        return list(self._edges)

    # ----- station line affiliation ------------------------------------
    def set_station_lines(self, station_name, lines):
        """Register lines serving a station, merging with existing ones.

        Args:
            station_name: Official station name.
            lines: Iterable of line names.
        """
        current = self.station_lines.setdefault(station_name, [])
        if isinstance(lines, str):
            lines = [lines]
        for line in lines:
            if line not in current:
                current.append(line)
