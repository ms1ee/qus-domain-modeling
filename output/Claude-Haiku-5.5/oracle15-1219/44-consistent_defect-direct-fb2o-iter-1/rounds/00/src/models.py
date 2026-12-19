"""Graph data structures used to model the Beijing Subway network.

Station numbers are assigned by the caller (see ``network.SubwayNetwork``);
the Graph only stores adjacency information and station-to-line metadata.
The graph is directed: an edge is usable only in the direction it was added.
"""


class Edge:
    """A directed, weighted connection between two stations on one line.

    Attributes:
        source: Station number of the origin.
        dest: Station number of the destination.
        distance: Physical distance in meters (also used as the edge weight).
        line: Name of the subway line this connection belongs to.
    """

    __slots__ = ("source", "dest", "distance", "line")

    def __init__(self, source, dest, distance, line):
        if isinstance(distance, bool) or not isinstance(distance, (int, float)):
            raise TypeError("Edge distance must be a number of meters")
        if distance < 0:
            raise ValueError("Edge distance must be non-negative")
        self.source = source
        self.dest = dest
        self.distance = distance
        self.line = line

    @property
    def weight(self):
        """Edge weight used by path-finding (equal to the distance in meters)."""
        return self.distance

    def __repr__(self):
        return (
            f"Edge({self.source!r}->{self.dest!r}, "
            f"{self.distance} m, line={self.line!r})"
        )


class Graph:
    """Weighted directed graph stored as adjacency lists.

    Attributes:
        station_lines: dict mapping station name -> list of line names.
    """

    def __init__(self):
        self._adjacency = {}
        self.station_lines = {}

    def add_node(self, node):
        """Add a node (station number) if it does not exist yet."""
        self._adjacency.setdefault(node, [])

    def has_node(self, node):
        """Return True if the node exists in the graph."""
        return node in self._adjacency

    def set_station_lines(self, station_name, lines):
        """Record the lines that serve a station (by station name)."""
        self.station_lines[station_name] = list(lines)

    def add_edge(self, edge):
        """Add a directed edge, creating its endpoint nodes if necessary."""
        if not isinstance(edge, Edge):
            raise TypeError("add_edge expects an Edge instance")
        self.add_node(edge.source)
        self.add_node(edge.dest)
        self._adjacency[edge.source].append(edge)

    def adj(self, node):
        """Return the list of outgoing edges of ``node`` (empty if unknown)."""
        return self._adjacency.get(node, [])

    def nodes(self):
        """Return the list of all node identifiers."""
        return list(self._adjacency.keys())

    def edges(self):
        """Iterate over all edges of the graph."""
        for edge_list in self._adjacency.values():
            yield from edge_list

    @property
    def num_vertices(self):
        """Number of nodes (stations)."""
        return len(self._adjacency)

    @property
    def num_edges(self):
        """Number of directed edges."""
        return sum(len(edge_list) for edge_list in self._adjacency.values())
