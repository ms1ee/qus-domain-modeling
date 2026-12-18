"""
Core graph data structures for the subway network.

``Graph`` stores a weighted adjacency-list representation keyed by station
numbers. Station numbers are assigned by the caller (see ``network.py``),
while ``station_lines`` maps official station names to the lines they serve.
"""


class Edge:
    """A directed, weighted connection between two stations.

    Attributes:
        source: Station number of the origin station.
        dest: Station number of the destination station.
        distance: Real inter-station distance in meters.
        line: Name of the subway line the connection belongs to.
    """

    __slots__ = ("source", "dest", "distance", "line")

    def __init__(self, source, dest, distance, line):
        if distance < 0:
            raise ValueError("Edge distance must be non-negative")
        self.source = source
        self.dest = dest
        self.distance = float(distance)
        self.line = line

    @property
    def weight(self):
        """Base weight used by path algorithms (equal to the distance in meters)."""
        return self.distance

    def __repr__(self):
        return f"Edge({self.source!r} -> {self.dest!r}, {self.distance}m, {self.line!r})"


class Graph:
    """Weighted directed graph with adjacency lists.

    Each connection is stored only in the direction it was added, so a
    bidirectional track segment must be added as two edges.
    """

    def __init__(self):
        # station name -> list of line names served by that station
        self.station_lines = {}
        # station number -> list of outgoing Edge objects
        self.adjacency = {}

    def set_station_lines(self, station_name, lines):
        """Record the lines served by a station."""
        self.station_lines[station_name] = list(lines)

    def add_edge(self, edge):
        """Add a directed edge to the graph.

        Args:
            edge: An ``Edge`` instance.

        Raises:
            TypeError: If ``edge`` is not an ``Edge``.
        """
        if not isinstance(edge, Edge):
            raise TypeError("add_edge expects an Edge instance")
        self.adjacency.setdefault(edge.source, []).append(edge)
        self.adjacency.setdefault(edge.dest, [])

    def neighbors(self, node):
        """Return the outgoing edges of a station number (empty list if unknown)."""
        return self.adjacency.get(node, [])

    def nodes(self):
        """Return all station numbers known to the graph."""
        return list(self.adjacency.keys())

    def edge_count(self):
        """Return the total number of directed edges."""
        return sum(len(edges) for edges in self.adjacency.values())

    def has_edge(self, source, dest, line=None):
        """Check whether a directed edge exists (optionally on a specific line)."""
        for edge in self.neighbors(source):
            if edge.dest == dest and (line is None or edge.line == line):
                return True
        return False

    def lines_of(self, station_name):
        """Return the lines served by a station name."""
        return list(self.station_lines.get(station_name, []))
