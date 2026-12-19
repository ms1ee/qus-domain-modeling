"""Core graph data structures used by the subway network.

``Edge`` is a weighted connection, and ``Graph`` is an adjacency list
representation of a weighted undirected graph: every added connection can
be traversed in both directions. Station numbers are assigned by the caller
(see ``subway_network.SubwayNetwork``), not by ``Graph``.
"""


class Edge:
    """A weighted connection between two stations.

    Attributes:
        source: Station number of the origin.
        dest: Station number of the destination.
        distance: Physical distance in meters.
        line: Name of the subway line this connection belongs to.
    """

    __slots__ = ("source", "dest", "distance", "line")

    def __init__(self, source, dest, distance, line):
        self.source = source
        self.dest = dest
        self.distance = distance
        self.line = line

    @property
    def weight(self):
        """Edge weight used by shortest path algorithms (equals distance)."""
        return self.distance

    def __repr__(self):
        return (f"Edge(source={self.source!r}, dest={self.dest!r}, "
                f"distance={self.distance!r}, line={self.line!r})")


class Graph:
    """Weighted undirected graph stored as adjacency lists.

    Adding an edge stores it in both directions, so every connection can be
    traversed from either endpoint.

    Attributes:
        station_lines: Mapping from station name to the list of line names
            serving that station.
    """

    def __init__(self):
        self._adj = {}
        self._edge_count = 0
        self.station_lines = {}

    # ------------------------------------------------------------------
    # Vertex management
    # ------------------------------------------------------------------
    def add_vertex(self, v):
        """Add a vertex (station number) if it does not already exist."""
        self._adj.setdefault(v, [])

    def has_vertex(self, v):
        """Return True if vertex ``v`` exists in the graph."""
        return v in self._adj

    def vertices(self):
        """Return a list of all vertices."""
        return list(self._adj.keys())

    @property
    def num_vertices(self):
        """Number of vertices in the graph."""
        return len(self._adj)

    @property
    def num_edges(self):
        """Number of undirected connections added to the graph."""
        return self._edge_count

    # ------------------------------------------------------------------
    # Edge management
    # ------------------------------------------------------------------
    def add_edge(self, edge):
        """Add a connection usable in both directions.

        The edge is stored under its source and, as a reversed copy, under
        its destination, creating endpoints if necessary.
        """
        self.add_vertex(edge.source)
        self.add_vertex(edge.dest)
        self._adj[edge.source].append(edge)
        if edge.source != edge.dest:
            self._adj[edge.dest].append(Edge(edge.dest, edge.source, edge.distance, edge.line))
        self._edge_count += 1

    def adj(self, v):
        """Return the edges leaving vertex ``v`` (empty list if unknown)."""
        return self._adj.get(v, [])

    def edges(self):
        """Iterate over all stored directed edge records in the graph."""
        for edge_list in self._adj.values():
            for edge in edge_list:
                yield edge

    def update_edge_distance(self, a, b, distance):
        """Update the distance of every edge between ``a`` and ``b``.

        Both stored directions (a->b and b->a) are updated.

        Returns:
            int: Number of edge records updated.
        """
        count = 0
        for edge in self._adj.get(a, []):
            if edge.dest == b:
                edge.distance = distance
                count += 1
        if a != b:
            for edge in self._adj.get(b, []):
                if edge.dest == a:
                    edge.distance = distance
                    count += 1
        return count

    # ------------------------------------------------------------------
    # Station line bookkeeping
    # ------------------------------------------------------------------
    def set_station_lines(self, station_name, lines):
        """Set the lines serving a station (by name)."""
        self.station_lines[station_name] = list(lines)

    def get_station_lines(self, station_name):
        """Return a copy of the lines serving a station."""
        return list(self.station_lines.get(station_name, []))
