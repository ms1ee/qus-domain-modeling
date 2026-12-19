"""
Core graph data structures for the subway network.

Station numbers (integers) are assigned by the caller (see
``data_loader.build_network``); the ``Graph`` only stores adjacency lists
keyed by those numbers.
"""


class Edge:
    """A directed traversal step between two stations on a subway line.

    Attributes:
        source: station number the edge starts from.
        dest: station number the edge ends at.
        distance: physical distance in meters.
        weight: edge weight used by shortest-path algorithms (equals distance).
        line: name of the subway line the edge belongs to.
    """

    __slots__ = ("source", "dest", "distance", "weight", "line")

    def __init__(self, source, dest, distance, line):
        if distance < 0:
            raise ValueError("Edge distance must be non-negative")
        self.source = source
        self.dest = dest
        self.distance = distance
        self.weight = distance
        self.line = line

    def __repr__(self):
        return (f"Edge(source={self.source}, dest={self.dest}, "
                f"distance={self.distance}, line={self.line!r})")


class Graph:
    """A weighted undirected graph of subway stations.

    The adjacency structure ``adj`` maps each station number to the list of
    outgoing ``Edge`` objects. Every undirected connection is stored as two
    directed edges (one per direction) so that path reconstruction yields
    edges in travel order.

    Attributes:
        adj: dict mapping station number -> list[Edge].
        station_lines: dict mapping station name -> list of line names.
    """

    def __init__(self):
        self.adj = {}
        self.station_lines = {}
        self._edge_count = 0

    def add_vertex(self, v):
        """Ensure station number ``v`` exists in the graph."""
        self.adj.setdefault(v, [])

    def set_station_lines(self, station_name, lines):
        """Record the lines serving ``station_name`` (duplicates removed, order kept)."""
        self.station_lines[station_name] = list(dict.fromkeys(lines))

    def add_edge(self, edge):
        """Add an undirected connection described by ``edge``."""
        self.add_vertex(edge.source)
        self.add_vertex(edge.dest)
        self.adj[edge.source].append(edge)
        reverse = Edge(edge.dest, edge.source, edge.distance, edge.line)
        self.adj[edge.dest].append(reverse)
        self._edge_count += 1

    def neighbors(self, v):
        """Return the list of outgoing edges from station number ``v``."""
        return self.adj.get(v, [])

    def vertices(self):
        """Return a list of all station numbers."""
        return list(self.adj.keys())

    def vertex_count(self):
        """Return the number of stations in the graph."""
        return len(self.adj)

    def edge_count(self):
        """Return the number of undirected connections in the graph."""
        return self._edge_count

    def lines(self):
        """Return the sorted set of all line names referenced by edges or stations."""
        result = set()
        for edges in self.adj.values():
            for e in edges:
                result.add(e.line)
        for lines in self.station_lines.values():
            result.update(lines)
        return sorted(result)
