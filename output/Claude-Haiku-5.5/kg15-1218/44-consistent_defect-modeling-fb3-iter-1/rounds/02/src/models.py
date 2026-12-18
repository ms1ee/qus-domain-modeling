"""Core graph data structures used by the subway network model.

Stations are identified by integer numbers assigned by the caller (see
``network.SubwayNetwork``). ``Graph`` stores an adjacency list of ``Edge``
objects. Each connection can be traversed in both directions: adding an edge
also registers its reverse traversal (deduplicated), so that a connection
listed in only one direction in the data remains usable both ways.
"""


class Edge:
    """A weighted connection between two stations.

    Attributes:
        source: Station number the connection leaves from.
        dest: Station number the connection arrives at.
        distance: Physical distance in meters (also used as the edge weight).
        line: Name of the subway line this connection belongs to.
    """

    __slots__ = ("source", "dest", "distance", "line")

    def __init__(self, source, dest, distance, line):
        self.source = source
        self.dest = dest
        self.distance = float(distance)
        self.line = line

    @property
    def weight(self):
        """Edge weight used by path algorithms (equal to the distance in meters)."""
        return self.distance

    def __repr__(self):
        return f"Edge({self.source}->{self.dest}, {self.distance:.0f}m, line={self.line!r})"


class Graph:
    """A weighted graph with adjacency lists.

    Attributes:
        station_lines: Mapping from station name to the list of line names
            serving that station.
    """

    def __init__(self):
        self._adjacency = {}
        self._keys = set()
        self._edge_count = 0
        self.station_lines = {}

    @property
    def node_count(self):
        """Number of nodes (stations) in the graph."""
        return len(self._adjacency)

    @property
    def edge_count(self):
        """Number of traversable directed edges stored in the graph."""
        return self._edge_count

    def add_node(self, node):
        """Ensure a node exists in the graph."""
        self._adjacency.setdefault(node, [])

    def has_node(self, node):
        """Return True if the node exists in the graph."""
        return node in self._adjacency

    def nodes(self):
        """Return a list of all node identifiers."""
        return list(self._adjacency.keys())

    def neighbors(self, node):
        """Return the list of outgoing edges of ``node`` (empty if unknown)."""
        return self._adjacency.get(node, [])

    def _store(self, edge):
        """Store one traversal direction of an edge unless it already exists."""
        key = (edge.source, edge.dest, edge.line)
        if key in self._keys:
            return
        self._keys.add(key)
        self.add_node(edge.source)
        self._adjacency[edge.source].append(edge)
        self._edge_count += 1

    def add_edge(self, edge):
        """Add a connection, traversable in both directions.

        Duplicate traversals (same source, dest and line) are stored only once.
        """
        self.add_node(edge.source)
        self.add_node(edge.dest)
        self._store(edge)
        if edge.source != edge.dest:
            self._store(Edge(edge.dest, edge.source, edge.distance, edge.line))

    def edges(self):
        """Iterate over all stored directed edges in the graph."""
        for outgoing in self._adjacency.values():
            for edge in outgoing:
                yield edge

    def set_station_lines(self, station_name, lines):
        """Set the list of lines serving a station (replaces any previous value)."""
        self.station_lines[station_name] = list(lines)

    def get_station_lines(self, station_name):
        """Return a copy of the lines serving a station (empty if unknown)."""
        return list(self.station_lines.get(station_name, []))

    def add_station_line(self, station_name, line):
        """Add a single line to a station's line list if it is not already present."""
        lines = self.station_lines.setdefault(station_name, [])
        if line not in lines:
            lines.append(line)
