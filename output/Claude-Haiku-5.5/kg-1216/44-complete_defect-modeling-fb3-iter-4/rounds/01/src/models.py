"""Core graph data structures: weighted undirected graph with adjacency lists.

Station numbers are assigned by the caller (see network.py); the Graph only
stores them. Station names and their line affiliations are kept in
``station_lines`` keyed by station name.
"""


class Edge:
    """A weighted, line-labelled connection between two stations.

    Attributes:
        source: Station number of the origin end of the edge.
        dest: Station number of the destination end of the edge.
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
        """Edge weight used by shortest path search (the distance in meters)."""
        return self.distance

    def __repr__(self):
        return "Edge(%r, %r, %r, %r)" % (self.source, self.dest, self.distance, self.line)


class Graph:
    """Weighted undirected graph represented with adjacency lists.

    The adjacency list maps each station number to the list of edges leaving
    that station. Every undirected connection is stored twice (once per
    direction) so that traversal from either end is O(degree).
    """

    def __init__(self):
        self._adj = {}
        self._edge_count = 0
        # Mapping: station name -> list of line names serving that station.
        self.station_lines = {}

    # ------------------------------------------------------------------
    # Node management
    # ------------------------------------------------------------------
    def add_node(self, station_number):
        """Register a station number as a vertex of the graph."""
        self._adj.setdefault(station_number, [])

    def has_node(self, station_number):
        """Return True if the station number is a vertex of the graph."""
        return station_number in self._adj

    def nodes(self):
        """Return the list of all station numbers in the graph."""
        return list(self._adj.keys())

    @property
    def node_count(self):
        """Number of vertices (stations) in the graph."""
        return len(self._adj)

    @property
    def edge_count(self):
        """Number of undirected edges (connections) in the graph."""
        return self._edge_count

    def set_station_lines(self, station_name, lines):
        """Record the lines serving a station, removing duplicates in order.

        Args:
            station_name: Official station name.
            lines: Iterable of line names.
        """
        unique = []
        for line in lines:
            if line not in unique:
                unique.append(line)
        self.station_lines[station_name] = unique

    # ------------------------------------------------------------------
    # Edge management
    # ------------------------------------------------------------------
    def add_edge(self, edge):
        """Add an undirected edge to the graph.

        Args:
            edge: An Edge whose source/dest are station numbers.

        Raises:
            ValueError: If the distance is negative.
        """
        if edge.distance < 0:
            raise ValueError("edge distance must be non-negative: %r" % (edge,))
        self.add_node(edge.source)
        self.add_node(edge.dest)
        self._adj[edge.source].append(edge)
        if edge.source != edge.dest:
            self._adj[edge.dest].append(Edge(edge.dest, edge.source, edge.distance, edge.line))
        self._edge_count += 1

    def adj(self, station_number):
        """Return the list of edges leaving the given station (empty if unknown)."""
        return self._adj.get(station_number, [])
