"""
Graph data model for the subway network.

The network is a weighted undirected graph. Vertices are station numbers
(integers assigned by the caller), edges carry the inter-station distance in
meters as their weight and the subway line they belong to.
"""


class Edge:
    """A weighted, undirected connection between two stations.

    Attributes:
        source: Station number of one endpoint.
        dest: Station number of the other endpoint.
        distance: Physical distance in meters.
        line: Name of the subway line this connection belongs to.
    """

    __slots__ = ("source", "dest", "distance", "line")

    def __init__(self, source, dest, distance, line):
        if source == dest:
            raise ValueError("an edge cannot connect a station to itself")
        if isinstance(distance, bool) or not isinstance(distance, (int, float)):
            raise TypeError("edge distance must be a number")
        if distance < 0:
            raise ValueError("edge distance cannot be negative")
        self.source = source
        self.dest = dest
        self.distance = distance
        self.line = line

    @property
    def weight(self):
        """Edge weight used by path algorithms (equal to the distance in meters)."""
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
        raise ValueError(f"vertex {vertex} is not an endpoint of this edge")

    def __repr__(self):
        return (f"Edge({self.source}, {self.dest}, "
                f"distance={self.distance}, line={self.line!r})")


class Graph:
    """Weighted undirected graph with adjacency lists.

    Station numbers are assigned by the caller. The graph additionally keeps
    ``station_lines``, a mapping from station name to the list of line names
    that serve the station, used for transfer-station identification.
    """

    def __init__(self):
        self._adj = {}
        self._edges = []
        self.station_lines = {}

    def add_vertex(self, vertex):
        """Register a vertex (station number) if it is not present yet."""
        self._adj.setdefault(vertex, [])

    def has_vertex(self, vertex):
        """Return True if ``vertex`` is part of the graph."""
        return vertex in self._adj

    def vertices(self):
        """Return a sorted list of all vertices."""
        return sorted(self._adj)

    def vertex_count(self):
        """Return the number of vertices."""
        return len(self._adj)

    def adj(self, vertex):
        """Return the list of edges incident to ``vertex`` (empty if unknown)."""
        return self._adj.get(vertex, [])

    def add_edge(self, edge):
        """Add an undirected edge, registering both endpoints as vertices."""
        if not isinstance(edge, Edge):
            raise TypeError("add_edge expects an Edge instance")
        self.add_vertex(edge.source)
        self.add_vertex(edge.dest)
        self._adj[edge.source].append(edge)
        self._adj[edge.dest].append(edge)
        self._edges.append(edge)

    def edges(self):
        """Return a list of all edges (each undirected edge appears once)."""
        return list(self._edges)

    def edge_count(self):
        """Return the number of edges."""
        return len(self._edges)

    def set_station_lines(self, station_name, lines):
        """Record the lines serving a station (duplicates removed, order kept)."""
        self.station_lines[station_name] = list(dict.fromkeys(lines))

    def get_station_lines(self, station_name):
        """Return the lines serving a station (empty list if unknown)."""
        return list(self.station_lines.get(station_name, []))

    def is_transfer_station(self, station_name):
        """Return True if the station is served by more than one line."""
        return len(self.station_lines.get(station_name, [])) > 1
