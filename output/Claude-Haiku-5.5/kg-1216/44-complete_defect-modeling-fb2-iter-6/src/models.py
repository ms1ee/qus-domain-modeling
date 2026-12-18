"""Graph data structures for the subway network.

Stations are identified by integer numbers that the caller assigns. The
``Graph`` stores an undirected weighted adjacency list in which every edge
is referenced from both of its endpoints.
"""


class Edge:
    """A weighted, undirected connection between two stations.

    Attributes:
        source: Station number of one endpoint.
        dest: Station number of the other endpoint.
        distance: Physical distance between the stations in meters.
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
        """Edge weight used by shortest-path algorithms (equal to distance)."""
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
        raise ValueError(f"Vertex {vertex} is not an endpoint of this edge")

    def __repr__(self):
        return (f"Edge({self.source}, {self.dest}, "
                f"distance={self.distance}, line={self.line!r})")


class Graph:
    """Weighted undirected graph with adjacency lists.

    Attributes:
        adjacency_list: dict mapping station number -> list of incident Edge objects.
        station_lines: dict mapping station name -> list of line names serving it.
    """

    def __init__(self):
        self.adjacency_list = {}
        self.station_lines = {}
        self._edges = []

    @property
    def node_count(self) -> int:
        """Number of stations (vertices) in the graph."""
        return len(self.adjacency_list)

    @property
    def edge_count(self) -> int:
        """Number of connections (undirected edges) in the graph."""
        return len(self._edges)

    def add_node(self, vertex):
        """Ensure ``vertex`` exists in the graph."""
        self.adjacency_list.setdefault(vertex, [])

    def add_edge(self, edge: Edge):
        """Insert an undirected edge into the graph.

        Raises:
            ValueError: If the edge has a negative weight.
        """
        if edge.weight < 0:
            raise ValueError("Edge weight must be non-negative")
        self.add_node(edge.source)
        self.add_node(edge.dest)
        self.adjacency_list[edge.source].append(edge)
        self.adjacency_list[edge.dest].append(edge)
        self._edges.append(edge)

    def adj(self, vertex):
        """Return the list of edges incident to ``vertex`` (empty if unknown)."""
        return self.adjacency_list.get(vertex, [])

    def nodes(self):
        """Return a list of all station numbers."""
        return list(self.adjacency_list.keys())

    def edges(self):
        """Return a list of all edges, each listed once."""
        return list(self._edges)

    def set_station_lines(self, station_name, lines):
        """Record the list of lines that serve a station (keyed by name)."""
        self.station_lines[station_name] = list(lines)

    def lines_of(self, station_name):
        """Return the lines serving a station name (empty list if unknown)."""
        return list(self.station_lines.get(station_name, []))
