"""
Graph data structures used to model the Beijing Subway network.

Station identifiers (vertices) are integers assigned by the caller
(see ``data_manager.SubwayNetwork``). The graph itself only deals with
numbers, edges and per-station line affiliations.
"""


class Edge:
    """
    A weighted, undirected connection between two stations.

    Attributes:
        source: Station number of one endpoint.
        dest: Station number of the other endpoint.
        weight: Actual inter-station distance in meters (same as distance).
        line: Name of the subway line operating this connection.
    """

    __slots__ = ("source", "dest", "weight", "line")

    def __init__(self, source, dest, distance, line):
        self.source = source
        self.dest = dest
        self.weight = distance
        self.line = line

    @property
    def distance(self):
        """Distance of the edge in meters (alias of ``weight``)."""
        return self.weight

    def other(self, vertex):
        """
        Return the endpoint opposite to ``vertex``.

        Raises:
            ValueError: If ``vertex`` is not an endpoint of this edge.
        """
        if vertex == self.source:
            return self.dest
        if vertex == self.dest:
            return self.source
        raise ValueError(f"Vertex {vertex} is not an endpoint of edge {self!r}")

    def __repr__(self):
        return (f"Edge(source={self.source}, dest={self.dest}, "
                f"distance={self.weight}, line={self.line!r})")


class Graph:
    """
    Weighted undirected graph represented with adjacency lists.

    Besides the adjacency structure, the graph keeps ``station_lines``, a
    mapping from station name to the list of lines serving that station.
    This is what makes transfer stations (multi-line interchanges) explicit.
    """

    def __init__(self):
        self._adj = {}          # vertex -> list[Edge]
        self._edges = []        # all edges, each stored once
        self.station_lines = {}  # station name -> list[str]

    # ----- vertices -------------------------------------------------------
    def add_vertex(self, vertex):
        """Add a vertex if it does not exist yet."""
        self._adj.setdefault(vertex, [])

    def has_vertex(self, vertex):
        """Return True if the vertex exists in the graph."""
        return vertex in self._adj

    def vertices(self):
        """Return a list of all vertices."""
        return list(self._adj.keys())

    def vertex_count(self):
        """Return the number of vertices."""
        return len(self._adj)

    # ----- station line information ---------------------------------------
    def set_station_lines(self, station_name, lines):
        """Set (replace) the lines serving a station."""
        self.station_lines[station_name] = list(lines)

    def lines_of(self, station_name):
        """Return the list of lines serving a station (empty if unknown)."""
        return list(self.station_lines.get(station_name, []))

    def is_transfer_station(self, station_name):
        """Return True if the station is served by more than one line."""
        return len(self.station_lines.get(station_name, [])) > 1

    # ----- edges ----------------------------------------------------------
    def add_edge(self, edge):
        """
        Add an undirected edge. Both endpoints are created if necessary.

        Raises:
            ValueError: For self-loops or negative weights.
        """
        if edge.source == edge.dest:
            raise ValueError("Self-loops are not allowed in the subway graph")
        if edge.weight < 0:
            raise ValueError("Edge weight (distance) must be non-negative")
        self.add_vertex(edge.source)
        self.add_vertex(edge.dest)
        self._adj[edge.source].append(edge)
        self._adj[edge.dest].append(edge)
        self._edges.append(edge)

    def adj(self, vertex):
        """Return the list of edges incident to ``vertex``."""
        return self._adj.get(vertex, [])

    def edges(self):
        """Return a list of all edges (each edge appears once)."""
        return list(self._edges)

    def edge_count(self):
        """Return the number of edges."""
        return len(self._edges)

    def find_edges(self, u, v, line=None):
        """Return all edges between ``u`` and ``v`` (optionally on ``line``)."""
        return [e for e in self._adj.get(u, [])
                if e.other(u) == v and (line is None or e.line == line)]

    def update_edge_distance(self, u, v, distance, line=None):
        """
        Update the distance of the edges between ``u`` and ``v``.

        Returns:
            int: Number of edges updated.
        """
        if distance < 0:
            raise ValueError("Distance must be non-negative")
        count = 0
        for edge in self.find_edges(u, v, line):
            edge.weight = distance
            count += 1
        return count

    def __contains__(self, vertex):
        return vertex in self._adj

    def __repr__(self):
        return f"Graph(vertices={self.vertex_count()}, edges={self.edge_count()})"
