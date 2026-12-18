"""Core graph data structures: weighted directed edges and the station graph.

Station numbers (integers) are assigned by the caller (see
``network.SubwayNetwork``); the graph itself only stores numbers.
"""


class Edge:
    """A directed, weighted connection between two station numbers.

    Attributes:
        source: Station number of the origin.
        dest: Station number of the destination.
        distance: Physical distance in meters.
        line: Name of the subway line the connection belongs to.
        weight: Edge weight used by path algorithms (equal to ``distance``).
    """

    __slots__ = ("source", "dest", "distance", "line", "weight")

    def __init__(self, source, dest, distance, line):
        self.source = source
        self.dest = dest
        self.distance = distance
        self.line = line
        self.weight = distance

    def __repr__(self):
        return f"Edge({self.source!r}, {self.dest!r}, {self.distance!r}, {self.line!r})"


class Graph:
    """Weighted directed graph stored as adjacency lists.

    Each connection is usable only in its listed direction. The graph also
    keeps ``station_lines``, mapping station names to the lines serving them.
    """

    def __init__(self):
        self._adj = {}
        self._edge_count = 0
        self.station_lines = {}

    # ----- vertex management -------------------------------------------------
    def add_node(self, v):
        """Add vertex ``v`` if it does not already exist."""
        if v not in self._adj:
            self._adj[v] = []

    def has_node(self, v):
        """Return True if vertex ``v`` exists in the graph."""
        return v in self._adj

    def vertices(self):
        """Return a list of all vertices."""
        return list(self._adj.keys())

    def num_vertices(self):
        """Return the number of vertices."""
        return len(self._adj)

    # ----- edge management ---------------------------------------------------
    def add_edge(self, edge):
        """Add a directed edge, creating its endpoints if necessary."""
        if not isinstance(edge, Edge):
            raise TypeError("add_edge expects an Edge instance")
        self.add_node(edge.source)
        self.add_node(edge.dest)
        self._adj[edge.source].append(edge)
        self._edge_count += 1

    def adj(self, v):
        """Return the list of outgoing edges of vertex ``v``."""
        return self._adj.get(v, [])

    def edges(self):
        """Yield every edge in the graph."""
        for outgoing in self._adj.values():
            for edge in outgoing:
                yield edge

    def num_edges(self):
        """Return the number of directed edges."""
        return self._edge_count

    # ----- station metadata --------------------------------------------------
    def set_station_lines(self, station_name, lines):
        """Record the lines serving a station (by station name)."""
        self.station_lines[station_name] = list(lines)

    def get_station_lines(self, station_name):
        """Return a copy of the lines serving a station."""
        return list(self.station_lines.get(station_name, []))
