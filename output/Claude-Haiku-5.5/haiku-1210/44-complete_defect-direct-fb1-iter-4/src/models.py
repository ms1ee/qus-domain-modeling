"""Graph data structures used to model the subway network.

Station numbers (node identifiers) are assigned by the caller; the Graph
only stores adjacency information keyed by those numbers.
"""


class Edge:
    """An undirected weighted edge between two stations.

    Attributes:
        source: Station number of one endpoint.
        dest: Station number of the other endpoint.
        distance: Physical distance between the stations in meters.
        line: Name of the subway line this segment belongs to.
    """

    def __init__(self, source, dest, distance, line):
        self.source = source
        self.dest = dest
        self.distance = distance
        self.line = line

    @property
    def weight(self):
        """The edge weight used by shortest-path algorithms (distance in meters)."""
        return self.distance

    def other(self, node):
        """Return the endpoint opposite to ``node``.

        Raises:
            ValueError: If ``node`` is not an endpoint of this edge.
        """
        if node == self.source:
            return self.dest
        if node == self.dest:
            return self.source
        raise ValueError(f"node {node!r} is not an endpoint of {self!r}")

    def __repr__(self):
        return (
            f"Edge(source={self.source!r}, dest={self.dest!r}, "
            f"distance={self.distance!r}, line={self.line!r})"
        )


class Graph:
    """A weighted undirected graph stored as adjacency lists.

    Attributes:
        station_lines: Mapping of station name to the list of lines serving it.
    """

    def __init__(self):
        self._adj = {}
        self.station_lines = {}

    def add_node(self, node):
        """Ensure ``node`` exists in the graph."""
        self._adj.setdefault(node, [])

    def set_station_lines(self, station_name, lines):
        """Record the subway lines that serve a station."""
        self.station_lines[station_name] = list(lines)

    def add_edge(self, edge):
        """Add an undirected edge; it is stored in both endpoint adjacency lists.

        Any object exposing ``source``, ``dest``, ``distance`` and ``line``
        attributes is accepted (duck typing), so Edge instances created from
        differently named copies of this module still work.
        """
        for attr in ("source", "dest", "distance", "line"):
            if not hasattr(edge, attr):
                raise TypeError(f"add_edge expects an Edge-like object, missing {attr!r}")
        self.add_node(edge.source)
        self.add_node(edge.dest)
        self._adj[edge.source].append(edge)
        if edge.dest != edge.source:
            self._adj[edge.dest].append(edge)

    def adjacent(self, node):
        """Return the list of edges incident to ``node`` (empty if unknown)."""
        return self._adj.get(node, [])

    def has_node(self, node):
        return node in self._adj

    def nodes(self):
        """Return all node identifiers."""
        return list(self._adj.keys())

    def edges(self):
        """Return each undirected edge exactly once."""
        seen = set()
        result = []
        for edge_list in self._adj.values():
            for edge in edge_list:
                if id(edge) not in seen:
                    seen.add(id(edge))
                    result.append(edge)
        return result

    @property
    def num_nodes(self):
        return len(self._adj)

    @property
    def num_edges(self):
        return len(self.edges())
