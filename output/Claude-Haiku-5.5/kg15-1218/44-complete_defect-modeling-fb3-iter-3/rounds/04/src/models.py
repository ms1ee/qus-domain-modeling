"""Core graph data model for the subway network.

Station numbers (vertices) are assigned by the caller (see network.py).
The graph is an undirected weighted graph stored as adjacency lists.
"""


class Edge:
    """A weighted connection between two stations on a subway line.

    Attributes:
        source: station number of one endpoint.
        dest: station number of the other endpoint.
        distance: physical distance in meters (also used as the edge weight).
        line: name of the subway line the connection belongs to.
    """

    __slots__ = ("source", "dest", "distance", "line")

    def __init__(self, source, dest, distance, line):
        if distance is None or float(distance) < 0:
            raise ValueError("Edge distance must be a non-negative number")
        self.source = source
        self.dest = dest
        self.distance = float(distance)
        self.line = line

    @property
    def weight(self):
        """Edge weight used by shortest-path algorithms (equals distance in meters)."""
        return self.distance

    def other_end(self, node):
        """Return the endpoint opposite to ``node``."""
        if node == self.source:
            return self.dest
        if node == self.dest:
            return self.source
        raise ValueError(f"Node {node} is not an endpoint of this edge")

    def __repr__(self):
        return f"Edge({self.source}, {self.dest}, {self.distance}, {self.line!r})"


class Graph:
    """Weighted undirected graph of subway stations.

    Attributes:
        adjacency_list: dict mapping station number -> list of incident Edge objects.
        station_lines: dict mapping station name -> list of line names it serves.
    """

    def __init__(self):
        self.adjacency_list = {}
        self.station_lines = {}
        self._edges = []

    @property
    def node_count(self):
        """Number of stations (vertices) in the graph."""
        return len(self.adjacency_list)

    @property
    def edge_count(self):
        """Number of undirected connections (edges) in the graph."""
        return len(self._edges)

    def add_node(self, node):
        """Ensure that a station number exists as a vertex."""
        self.adjacency_list.setdefault(node, [])

    def has_node(self, node):
        """Return True if the station number is a vertex of the graph."""
        return node in self.adjacency_list

    def nodes(self):
        """Return the list of station numbers in the graph."""
        return list(self.adjacency_list)

    def set_station_lines(self, station_name, lines):
        """Record the lines served by a station (keyed by station name)."""
        self.station_lines[station_name] = list(lines)

    def add_edge(self, edge):
        """Add an undirected edge, registering both endpoints as vertices."""
        if edge.source == edge.dest:
            raise ValueError("Self-loop edges are not allowed")
        self.add_node(edge.source)
        self.add_node(edge.dest)
        self.adjacency_list[edge.source].append(edge)
        self.adjacency_list[edge.dest].append(edge)
        self._edges.append(edge)

    def neighbors(self, node):
        """Return a list of (neighbor_station_number, edge) pairs for ``node``."""
        return [(edge.other_end(node), edge) for edge in self.adjacency_list.get(node, [])]

    def edges(self):
        """Return all undirected edges of the graph exactly once."""
        return list(self._edges)
