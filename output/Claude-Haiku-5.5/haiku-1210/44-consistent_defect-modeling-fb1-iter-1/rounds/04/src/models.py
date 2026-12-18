"""
Graph data structures used by the subway network.

Stations are identified by station numbers (assigned by the caller, not by
``Graph``). The graph is a weighted *undirected* graph with adjacency lists:
adding an ``Edge`` makes it traversable in both directions, which models
real subway connections. Each connection is reported once by ``edges()``.
"""


class Edge:
    """A weighted connection between two stations on one line.

    Attributes:
        source: Station number of the origin station.
        dest: Station number of the destination station.
        distance: Physical distance between the stations in meters.
        line: Name of the subway line that operates this connection.
    """

    __slots__ = ("source", "dest", "distance", "line")

    def __init__(self, source, dest, distance, line):
        if distance < 0:
            raise ValueError("Edge distance must be non-negative")
        self.source = source
        self.dest = dest
        self.distance = distance
        self.line = line

    @property
    def weight(self):
        """The edge weight used by shortest-path algorithms (equal to distance)."""
        return self.distance

    def __repr__(self):
        return f"Edge({self.source!r} -> {self.dest!r}, {self.distance} m, {self.line!r})"


class Graph:
    """Weighted undirected graph with adjacency lists.

    Nodes are station numbers. Traversal uses adjacency lists in which each
    connection appears once per endpoint. ``station_lines`` maps official
    station names to the list of lines serving that station, which is used to
    identify transfer stations.
    """

    def __init__(self):
        # station number -> list of traversable edges leaving the node
        self._adjacency = {}
        # each connection, reported once
        self._connections = []
        # station name -> list of line names
        self.station_lines = {}

    # ----- node management -------------------------------------------------

    def add_node(self, node):
        """Add a node (station number) if it does not already exist."""
        if node not in self._adjacency:
            self._adjacency[node] = []

    def has_node(self, node):
        """Return True if the node exists in the graph."""
        return node in self._adjacency

    def nodes(self):
        """Return a list of all node identifiers."""
        return list(self._adjacency.keys())

    @property
    def num_nodes(self):
        """Number of nodes in the graph."""
        return len(self._adjacency)

    # ----- station line information ----------------------------------------

    def set_station_lines(self, station_name, lines):
        """Set the lines serving a station, removing duplicates while keeping order."""
        unique = []
        for line in lines:
            if line not in unique:
                unique.append(line)
        self.station_lines[station_name] = unique

    def get_station_lines(self, station_name):
        """Return a copy of the lines serving a station (empty list if unknown)."""
        return list(self.station_lines.get(station_name, []))

    # ----- edge management -------------------------------------------------

    def add_edge(self, edge):
        """Add an undirected connection between two stations.

        The edge is traversable from ``source`` to ``dest`` and from ``dest``
        to ``source``; both endpoints are created if necessary.
        """
        self.add_node(edge.source)
        self.add_node(edge.dest)
        self._connections.append(edge)
        self._adjacency[edge.source].append(edge)
        if edge.source != edge.dest:
            self._adjacency[edge.dest].append(Edge(edge.dest, edge.source, edge.distance, edge.line))

    def adjacent(self, node):
        """Return the edges traversable from a node (empty list if unknown)."""
        return self._adjacency.get(node, [])

    def edges(self):
        """Iterate over each connection once."""
        for edge in self._connections:
            yield edge

    @property
    def num_edges(self):
        """Total number of connections in the graph."""
        return len(self._connections)

    def find_edges(self, source, dest, line=None):
        """Return the traversable edges from ``source`` to ``dest``, optionally for one line."""
        result = []
        for edge in self.adjacent(source):
            if edge.dest == dest and (line is None or edge.line == line):
                result.append(edge)
        return result

    def remove_edges(self, source, dest, line=None):
        """Remove connections between ``source`` and ``dest`` (optionally for one line).

        Returns:
            int: Number of removed connections.
        """
        def matches(edge):
            return (edge.source == source and edge.dest == dest) or \
                   (edge.source == dest and edge.dest == source)

        removed = [e for e in self._connections if matches(e) and (line is None or e.line == line)]
        if not removed:
            return 0
        self._connections = [e for e in self._connections if e not in removed]
        for node in (source, dest):
            if node in self._adjacency:
                self._adjacency[node] = [
                    e for e in self._adjacency[node]
                    if not ((e.source == source and e.dest == dest) or
                            (e.source == dest and e.dest == source))
                    or not (line is None or e.line == line)
                ]
        return len(removed)
