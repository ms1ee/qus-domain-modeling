"""Core graph data structures: weighted directed edges and the subway graph."""


class Edge:
    """A directed, weighted connection between two stations.

    Attributes:
        source: station number of the origin of the connection.
        dest: station number of the destination of the connection.
        distance: physical distance in meters (also used as the edge weight).
        line: name of the subway line this connection belongs to.
    """

    __slots__ = ("source", "dest", "distance", "line")

    def __init__(self, source, dest, distance, line):
        self.source = source
        self.dest = dest
        self.distance = float(distance)
        self.line = line

    @property
    def weight(self):
        """Edge weight used by path algorithms (actual distance in meters)."""
        return self.distance

    def __repr__(self):
        return (
            f"Edge(source={self.source}, dest={self.dest}, "
            f"distance={self.distance}, line={self.line!r})"
        )


class Graph:
    """Weighted directed graph of subway stations.

    Station numbers are assigned by the caller. Each connection is stored only
    in the direction it is added, so bidirectional links must be added as two
    separate edges.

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
        """Add a directed edge, creating its endpoint nodes when necessary."""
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
        """Yield every directed edge of the graph."""
        for edge_list in self.adj.values():
            for edge in edge_list:
                yield edge

    @property
    def node_count(self):
        """Number of stations (nodes) in the graph."""
        return len(self.adj)

    @property
    def edge_count(self):
        """Number of directed edges in the graph."""
        return sum(len(edge_list) for edge_list in self.adj.values())
