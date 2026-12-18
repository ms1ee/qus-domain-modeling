"""Core graph data structures for the subway network.

The Graph is a weighted, directed adjacency-list graph. Station numbers are
assigned by the caller (see network.SubwayNetwork); Graph only stores them.
"""


class Edge:
    """A directed, weighted connection between two station nodes.

    Attributes:
        source: Station number of the origin node.
        dest: Station number of the destination node.
        distance: Physical distance in meters.
        weight: Edge weight used by shortest-path algorithms (equal to distance).
        line: Name of the subway line the connection belongs to.
    """

    __slots__ = ("source", "dest", "distance", "weight", "line")

    def __init__(self, source, dest, distance, line):
        self.source = source
        self.dest = dest
        self.distance = distance
        self.weight = distance
        self.line = line

    def set_distance(self, distance):
        """Update the physical distance and keep the weight in sync."""
        self.distance = distance
        self.weight = distance

    def __repr__(self):
        return f"Edge({self.source!r} -> {self.dest!r}, {self.distance} m, {self.line!r})"


class Graph:
    """Weighted directed graph stored as adjacency lists.

    Attributes:
        station_lines: dict mapping station name -> list of line names.
    """

    def __init__(self):
        self._adj = {}
        self.station_lines = {}

    # ----- node management -------------------------------------------------
    def add_node(self, node):
        """Register a node (station number) if it is not present yet."""
        self._adj.setdefault(node, [])

    def has_node(self, node):
        """Return True if the node exists in the graph."""
        return node in self._adj

    def nodes(self):
        """Return a list of all node identifiers."""
        return list(self._adj.keys())

    def node_count(self):
        """Return the number of nodes."""
        return len(self._adj)

    # ----- edge management -------------------------------------------------
    def add_edge(self, edge):
        """Add a directed edge, registering both endpoints if necessary."""
        self.add_node(edge.source)
        self.add_node(edge.dest)
        self._adj[edge.source].append(edge)

    def adjacent(self, node):
        """Return the list of outgoing edges of a node (empty if unknown)."""
        return self._adj.get(node, [])

    def edges(self):
        """Iterate over all edges in the graph."""
        for edges in self._adj.values():
            yield from edges

    def edge_count(self):
        """Return the total number of directed edges."""
        return sum(len(edges) for edges in self._adj.values())

    # ----- station metadata ------------------------------------------------
    def set_station_lines(self, station_name, lines):
        """Set the list of lines a station belongs to."""
        self.station_lines[station_name] = list(lines)

    def get_station_lines(self, station_name):
        """Return a copy of the line list for a station (empty if unknown)."""
        return list(self.station_lines.get(station_name, []))

    def __contains__(self, node):
        return node in self._adj

    def __len__(self):
        return self.node_count()
