"""Core graph data structures: weighted edges and an undirected weighted graph.

Station numbers (nodes) are integers assigned by the caller (see network.py).
"""

import sys


class Edge:
    """One directed half of a subway connection.

    Attributes:
        source: Station number the edge starts from.
        dest: Station number the edge leads to.
        distance: Physical distance between the stations in meters.
        line: Name of the subway line operating this connection.
    """

    __slots__ = ("source", "dest", "distance", "line")

    def __init__(self, source, dest, distance, line):
        self.source = source
        self.dest = dest
        self.distance = distance
        self.line = line

    @property
    def weight(self):
        """Edge weight used by shortest-path algorithms (equals distance in meters)."""
        return self.distance

    def reversed(self):
        """Return the opposite-direction copy of this edge."""
        return Edge(self.dest, self.source, self.distance, self.line)

    def __repr__(self):
        return f"Edge({self.source}->{self.dest}, {self.distance}m, {self.line!r})"


class Graph:
    """Weighted undirected graph stored as adjacency lists.

    Every add_edge call stores the edge in both adjacency lists, so the graph
    behaves as an undirected weighted graph.

    Attributes:
        station_lines: dict mapping station name -> list of line names.
    """

    def __init__(self):
        self._adjacency = {}      # station number -> list[Edge]
        self.station_lines = {}   # station name -> list[str]
        self._edge_count = 0      # number of undirected edges

    @property
    def node_count(self):
        """Number of stations (nodes) in the graph."""
        return len(self._adjacency)

    @property
    def edge_count(self):
        """Number of undirected connections (edges) in the graph."""
        return self._edge_count

    def add_node(self, node):
        """Ensure the node exists in the graph."""
        self._adjacency.setdefault(node, [])

    def has_node(self, node):
        """Return True if the node exists in the graph."""
        return node in self._adjacency

    def nodes(self):
        """Return the list of node identifiers."""
        return list(self._adjacency.keys())

    def adj(self, node):
        """Return the list of outgoing edges from the node (empty if unknown)."""
        return self._adjacency.get(node, [])

    def add_edge(self, edge):
        """Add an undirected edge to the graph."""
        self.add_node(edge.source)
        self.add_node(edge.dest)
        self._adjacency[edge.source].append(edge)
        self._adjacency[edge.dest].append(edge.reversed())
        self._edge_count += 1

    def remove_edges(self, u, v, line=None):
        """Remove connections between u and v (optionally only those on `line`).

        Returns:
            int: Number of undirected edges removed.
        """
        def matches_forward(edge):
            return edge.dest == v and (line is None or edge.line == line)

        def matches_backward(edge):
            return edge.dest == u and (line is None or edge.line == line)

        forward = self._adjacency.get(u, [])
        removed = [edge for edge in forward if matches_forward(edge)]
        if not removed:
            return 0
        self._adjacency[u] = [edge for edge in forward if not matches_forward(edge)]
        self._adjacency[v] = [edge for edge in self._adjacency.get(v, []) if not matches_backward(edge)]
        self._edge_count -= len(removed)
        return len(removed)

    def set_station_lines(self, station_name, lines):
        """Set the list of lines serving a station."""
        self.station_lines[station_name] = list(lines)

    def get_station_lines(self, station_name):
        """Return a copy of the lines serving a station."""
        return list(self.station_lines.get(station_name, []))

    def memory_usage_mb(self):
        """Estimate the memory used by the graph structures in megabytes."""
        total = sys.getsizeof(self._adjacency) + sys.getsizeof(self.station_lines)
        for node, edges in self._adjacency.items():
            total += sys.getsizeof(node) + sys.getsizeof(edges)
            for edge in edges:
                total += sys.getsizeof(edge)
        return total / (1024 * 1024)
