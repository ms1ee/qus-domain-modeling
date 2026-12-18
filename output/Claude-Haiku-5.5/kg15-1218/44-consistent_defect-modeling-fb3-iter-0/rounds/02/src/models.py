"""Core graph data structures: weighted edges and the subway graph."""


class _Weight(float):
    """Float-valued edge weight that can also be called like the method form ``weight()``.

    This lets ``edge.weight`` behave as the attribute named in the interface while
    remaining compatible with callers that invoke ``edge.weight()``.
    """

    __slots__ = ()

    def __call__(self):
        return float(self)


class Edge:
    """A weighted connection between two stations.

    Attributes:
        source: station number of the origin of the connection.
        dest: station number of the destination of the connection.
        distance: physical distance in meters.
        weight: edge weight used by path algorithms (equal to distance in meters).
        line: name of the subway line this connection belongs to.
    """

    __slots__ = ("source", "dest", "distance", "weight", "line")

    def __init__(self, source, dest, distance, line):
        self.source = source
        self.dest = dest
        self.distance = float(distance)
        self.weight = _Weight(distance)
        self.line = line

    def __repr__(self):
        return (
            f"Edge(source={self.source}, dest={self.dest}, "
            f"distance={self.distance}, line={self.line!r})"
        )


class Graph:
    """Weighted graph of subway stations stored as adjacency lists.

    Station numbers are assigned by the caller. Each edge is stored in the
    direction it is added; the caller decides whether to add the reverse edge.

    Attributes:
        adj: adjacency lists, mapping station number -> list[Edge].
        station_lines: mapping station name -> list of line names it belongs to.
    """

    def __init__(self):
        self.adj = {}
        self.station_lines = {}

    def set_station_lines(self, station_name, lines):
        """Record the list of lines serving a station."""
        self.station_lines[station_name] = list(lines)

    def add_node(self, node):
        """Ensure a station number exists as a node of the graph."""
        if node not in self.adj:
            self.adj[node] = []

    def add_edge(self, edge):
        """Add an edge, creating its endpoint nodes when necessary."""
        self.add_node(edge.source)
        self.add_node(edge.dest)
        self.adj[edge.source].append(edge)

    def adjacent(self, node):
        """Return the outgoing edges of a station number (empty list if none)."""
        return self.adj.get(node, [])

    def nodes(self):
        """Return the list of station numbers in the graph."""
        return list(self.adj.keys())

    def edges(self):
        """Yield every edge of the graph."""
        for edge_list in self.adj.values():
            for edge in edge_list:
                yield edge

    @property
    def node_count(self):
        """Number of stations (nodes) in the graph."""
        return len(self.adj)

    @property
    def edge_count(self):
        """Number of edges in the graph."""
        return sum(len(edge_list) for edge_list in self.adj.values())
