"""
Graph data structures used by the subway network.

Stations are identified by station numbers (assigned by the caller, not by
``Graph``). The graph is a weighted *directed* graph: an ``Edge`` can only be
traversed in the direction it was declared. Bidirectional connections are
modelled by adding two edges.
"""


class Edge:
    """A directed, weighted connection between two stations on one line.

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
    """Weighted directed graph with adjacency lists.

    Nodes are station numbers. ``station_lines`` maps official station names
    to the list of lines serving that station, which is used to identify
    transfer stations.
    """

    def __init__(self):
        # station number -> list of outgoing edges
        self._adjacency = {}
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
        """Add a directed edge, creating its endpoints if necessary."""
        self.add_node(edge.source)
        self.add_node(edge.dest)
        self._adjacency[edge.source].append(edge)

    def adjacent(self, node):
        """Return the outgoing edges of a node (empty list if unknown)."""
        return self._adjacency.get(node, [])

    def edges(self):
        """Iterate over all edges in the graph."""
        for edge_list in self._adjacency.values():
            for edge in edge_list:
                yield edge

    @property
    def num_edges(self):
        """Total number of directed edges in the graph."""
        return sum(len(edge_list) for edge_list in self._adjacency.values())

    def find_edges(self, source, dest, line=None):
        """Return the edges from ``source`` to ``dest``, optionally restricted to a line."""
        result = []
        for edge in self.adjacent(source):
            if edge.dest == dest and (line is None or edge.line == line):
                result.append(edge)
        return result

    def remove_edges(self, source, dest, line=None):
        """Remove edges from ``source`` to ``dest`` (optionally for one line).

        Returns:
            int: Number of removed edges.
        """
        if source not in self._adjacency:
            return 0
        before = len(self._adjacency[source])
        self._adjacency[source] = [
            edge
            for edge in self._adjacency[source]
            if not (edge.dest == dest and (line is None or edge.line == line))
        ]
        return before - len(self._adjacency[source])
