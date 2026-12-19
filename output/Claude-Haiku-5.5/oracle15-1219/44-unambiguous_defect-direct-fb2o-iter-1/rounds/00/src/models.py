"""Core domain models: exception hierarchy, edges and the weighted undirected graph."""


class SubwayError(Exception):
    """Base class for all errors raised by the subway fare system."""


class SubwayDataError(SubwayError):
    """Raised when the subway data file is missing or malformed."""


class InputFormatError(SubwayError):
    """Raised when a user query does not follow the expected format."""


class StationNotFoundError(SubwayError):
    """Raised when a referenced station does not exist."""


class InvalidQueryError(SubwayError):
    """Raised when a query is logically invalid (e.g. identical endpoints)."""


class RouteNotFoundError(SubwayError):
    """Raised when no route satisfies the query constraints."""


class FareCalculationError(SubwayError):
    """Raised when a fare cannot be calculated from the given input."""


class Edge:
    """An undirected connection between two stations on one subway line.

    Attributes:
        source: station number of one endpoint.
        dest: station number of the other endpoint.
        distance: physical distance between the endpoints in meters.
        line: name of the subway line this connection belongs to.
    """

    __slots__ = ("source", "dest", "distance", "line")

    def __init__(self, source, dest, distance, line):
        self.source = source
        self.dest = dest
        self.distance = distance
        self.line = line

    @property
    def weight(self):
        """Edge weight used by path algorithms (equal to the distance in meters)."""
        return self.distance

    def other(self, node):
        """Return the endpoint of this edge that is not ``node``.

        Raises:
            ValueError: if ``node`` is not an endpoint of this edge.
        """
        if node == self.source:
            return self.dest
        if node == self.dest:
            return self.source
        raise ValueError(f"node {node!r} is not an endpoint of {self!r}")

    def __repr__(self):
        return f"Edge({self.source!r}, {self.dest!r}, {self.distance!r}, {self.line!r})"


class Graph:
    """Weighted undirected graph with adjacency lists.

    Nodes are station numbers assigned by the caller. The ``station_lines``
    dictionary maps station names to the lines serving them.
    """

    def __init__(self):
        self._adj = {}
        self._edge_count = 0
        self.station_lines = {}

    def add_node(self, node):
        """Add a node if it does not exist yet."""
        self._adj.setdefault(node, [])

    def has_node(self, node):
        """Return True if the node exists in the graph."""
        return node in self._adj

    def add_edge(self, edge):
        """Add an undirected edge; it is registered in both endpoints' adjacency lists."""
        if edge.source == edge.dest:
            raise ValueError("self-loops are not allowed")
        self.add_node(edge.source)
        self.add_node(edge.dest)
        self._adj[edge.source].append(edge)
        self._adj[edge.dest].append(edge)
        self._edge_count += 1

    def set_station_lines(self, station_name, lines):
        """Set the list of lines serving a station (duplicates removed, order kept)."""
        unique = []
        for line in lines:
            if line not in unique:
                unique.append(line)
        self.station_lines[station_name] = unique

    def adj(self, node):
        """Return the list of edges incident to ``node`` (empty if unknown)."""
        return self._adj.get(node, [])

    def nodes(self):
        """Return a list of all node identifiers."""
        return list(self._adj)

    def edges_between(self, u, v):
        """Return all edges connecting nodes ``u`` and ``v``."""
        return [e for e in self.adj(u) if e.other(u) == v]

    def edges(self):
        """Return every edge exactly once."""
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
        return self._edge_count
