"""Graph data structures for the subway network.

The graph is a weighted undirected graph. Station numbers (vertices) are
assigned by the caller (see ``data_manager.SubwayNetwork``).
"""


class Edge:
    """An undirected weighted edge between two station nodes.

    Attributes:
        source: Station number of one endpoint.
        dest: Station number of the other endpoint.
        distance: Physical distance between the stations in meters.
        weight: Edge weight used by the shortest-path search (equals distance).
        line: Name of the subway line this edge belongs to.
    """

    __slots__ = ("source", "dest", "distance", "weight", "line")

    def __init__(self, source, dest, distance, line):
        if isinstance(distance, bool) or not isinstance(distance, (int, float)):
            raise TypeError(f"Edge distance must be a number, got {distance!r}")
        if distance < 0:
            raise ValueError(f"Edge distance must not be negative, got {distance}")
        self.source = source
        self.dest = dest
        self.distance = distance
        self.weight = distance
        self.line = line

    def other(self, vertex):
        """Return the endpoint of this edge that is not ``vertex``.

        Args:
            vertex: One endpoint station number.

        Returns:
            The opposite endpoint station number.

        Raises:
            ValueError: If ``vertex`` is not an endpoint of this edge.
        """
        if vertex == self.source:
            return self.dest
        if vertex == self.dest:
            return self.source
        raise ValueError(f"Vertex {vertex} is not an endpoint of {self!r}")

    def __repr__(self):
        return (f"Edge({self.source}, {self.dest}, "
                f"distance={self.distance}, line={self.line!r})")


class Graph:
    """Weighted undirected graph stored as adjacency lists.

    Attributes:
        graph: Adjacency dictionary ``{station number: [Edge, ...]}``.
        station_lines: Mapping ``{station name: [line names]}``. Stations
            served by more than one line are interchange (transfer) stations.
    """

    def __init__(self):
        self.graph = {}
        self.station_lines = {}
        self._edges = []

    def add_vertex(self, vertex):
        """Add a station node if it does not exist yet."""
        self.graph.setdefault(vertex, [])

    def set_station_lines(self, station_name, lines):
        """Record the subway lines serving a station.

        Args:
            station_name: Official station name.
            lines: Iterable of line names (duplicates are removed, order kept).
        """
        if isinstance(lines, str):
            lines = [lines]
        unique = []
        for line in lines:
            if line not in unique:
                unique.append(line)
        self.station_lines[station_name] = unique

    def add_edge(self, edge):
        """Add an undirected edge, creating its endpoint vertices if needed."""
        self.add_vertex(edge.source)
        self.add_vertex(edge.dest)
        self.graph[edge.source].append(edge)
        if edge.dest != edge.source:
            self.graph[edge.dest].append(edge)
        self._edges.append(edge)

    def adj(self, vertex):
        """Return the list of edges incident to ``vertex``."""
        return self.graph.get(vertex, [])

    def has_vertex(self, vertex):
        """Return True if the station number exists in the graph."""
        return vertex in self.graph

    def vertices(self):
        """Return all station numbers."""
        return list(self.graph.keys())

    def edges(self):
        """Return all edges (each undirected edge appears once)."""
        return list(self._edges)

    def num_vertices(self):
        """Return the number of station nodes."""
        return len(self.graph)

    def num_edges(self):
        """Return the number of undirected edges."""
        return len(self._edges)

    def lines_of(self, station_name):
        """Return a copy of the line names serving a station."""
        return list(self.station_lines.get(station_name, []))

    def is_transfer_station(self, station_name):
        """Return True if the station is served by more than one line."""
        return len(self.station_lines.get(station_name, [])) > 1
