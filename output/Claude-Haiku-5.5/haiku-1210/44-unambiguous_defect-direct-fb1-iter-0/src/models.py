"""Graph data structures for the subway network.

Station numbers (integers) are assigned by the caller (see
``subway_network.SubwayNetwork``); ``Graph`` only stores them.
"""


class Edge:
    """An undirected weighted edge between two station numbers.

    Attributes:
        source: Station number of one endpoint.
        dest: Station number of the other endpoint.
        distance: Actual distance between the stations in meters.
        line: Name of the subway line this connection belongs to.
    """

    __slots__ = ("source", "dest", "distance", "line")

    def __init__(self, source, dest, distance, line):
        if distance < 0:
            raise ValueError("edge distance must be non-negative")
        self.source = source
        self.dest = dest
        self.distance = distance
        self.line = line

    @property
    def weight(self):
        """Edge weight used by shortest-path algorithms (equal to the distance)."""
        return self.distance

    @weight.setter
    def weight(self, value):
        self.distance = value

    def other(self, vertex):
        """Return the endpoint opposite to ``vertex``.

        Raises:
            ValueError: If ``vertex`` is not an endpoint of this edge.
        """
        if vertex == self.source:
            return self.dest
        if vertex == self.dest:
            return self.source
        raise ValueError(f"vertex {vertex!r} is not an endpoint of this edge")

    def connects(self, u, v):
        """Return True if this edge joins ``u`` and ``v`` in either direction."""
        return (self.source == u and self.dest == v) or (self.source == v and self.dest == u)

    def __repr__(self):
        return f"Edge({self.source!r}, {self.dest!r}, {self.distance!r}, {self.line!r})"


class Graph:
    """Weighted undirected graph stored as adjacency lists.

    Attributes:
        station_lines: Mapping of station name -> list of line names the
            station belongs to (interchange stations have several lines).
    """

    def __init__(self):
        self._adjacency = {}   # vertex -> list[Edge]
        self._edges = []       # unique list of all edges
        self.station_lines = {}

    # ----- vertex management -------------------------------------------------
    def add_node(self, vertex):
        """Add a vertex if it does not already exist."""
        self._adjacency.setdefault(vertex, [])

    def has_node(self, vertex) -> bool:
        """Return True if ``vertex`` is part of the graph."""
        return vertex in self._adjacency

    def vertices(self) -> list:
        """Return the list of vertices."""
        return list(self._adjacency.keys())

    # ----- edge management ---------------------------------------------------
    def add_edge(self, edge: Edge):
        """Add an undirected edge; both endpoints are created if necessary.

        Raises:
            ValueError: If the edge is a self-loop.
        """
        if edge.source == edge.dest:
            raise ValueError("self-loops are not supported")
        self.add_node(edge.source)
        self.add_node(edge.dest)
        self._adjacency[edge.source].append(edge)
        self._adjacency[edge.dest].append(edge)
        self._edges.append(edge)

    def adj(self, vertex) -> list:
        """Return the list of edges incident to ``vertex`` (empty if unknown)."""
        return self._adjacency.get(vertex, [])

    def edges_between(self, u, v) -> list:
        """Return all edges joining ``u`` and ``v``."""
        return [e for e in self._adjacency.get(u, []) if e.connects(u, v)]

    def edges(self) -> list:
        """Return a copy of the list of unique edges."""
        return list(self._edges)

    @property
    def V(self) -> int:
        """Number of vertices."""
        return len(self._adjacency)

    @property
    def E(self) -> int:
        """Number of unique edges."""
        return len(self._edges)

    # ----- station line information -----------------------------------------
    def set_station_lines(self, station_name, lines):
        """Set the list of lines for a station name."""
        self.station_lines[station_name] = list(lines)

    def get_station_lines(self, station_name) -> list:
        """Return the lines of a station (empty list if unknown)."""
        return list(self.station_lines.get(station_name, []))

    def __len__(self):
        return self.V
