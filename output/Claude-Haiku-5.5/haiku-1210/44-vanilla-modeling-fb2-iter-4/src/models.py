"""Core data models: weighted undirected graph and route-related records."""

from dataclasses import dataclass, field


class Edge:
    """A weighted, line-labelled connection between two station numbers.

    Attributes:
        source: Station number of one endpoint.
        dest: Station number of the other endpoint.
        distance: Physical distance in meters (used as the edge weight).
        line: Name of the subway line this connection belongs to.
    """

    __slots__ = ("source", "dest", "distance", "line")

    def __init__(self, source, dest, distance, line):
        if distance < 0:
            raise ValueError("Edge distance must be non-negative")
        self.source = source
        self.dest = dest
        self.distance = distance
        self.line = line

    @property
    def weight(self):
        """Edge weight, identical to the physical distance in meters."""
        return self.distance

    def other(self, vertex):
        """Return the endpoint opposite to ``vertex``."""
        if vertex == self.source:
            return self.dest
        if vertex == self.dest:
            return self.source
        raise ValueError(f"Vertex {vertex} is not an endpoint of this edge")

    def __repr__(self):
        return f"Edge({self.source}->{self.dest}, {self.distance}m, {self.line!r})"


class Graph:
    """Weighted undirected graph with adjacency lists.

    Station numbers are assigned by the caller. The graph also keeps a
    mapping from station names to the lines serving them.
    """

    def __init__(self):
        self._adjacency = {}
        self._edge_count = 0
        self.station_lines = {}

    @property
    def node_count(self):
        """Number of vertices (stations)."""
        return len(self._adjacency)

    @property
    def edge_count(self):
        """Number of undirected edges (connections)."""
        return self._edge_count

    def add_node(self, vertex):
        """Register a vertex if it is not already present."""
        self._adjacency.setdefault(vertex, [])

    def has_node(self, vertex):
        """Return True if the vertex exists in the graph."""
        return vertex in self._adjacency

    def nodes(self):
        """Return a list of all vertices."""
        return list(self._adjacency.keys())

    def set_station_lines(self, station_name, lines):
        """Record the list of lines serving a station (keyed by station name)."""
        self.station_lines[station_name] = list(lines)

    def add_edge(self, edge):
        """Add an undirected edge to the graph (stored in both adjacency lists)."""
        if not isinstance(edge, Edge):
            raise TypeError("add_edge expects an Edge instance")
        self.add_node(edge.source)
        self.add_node(edge.dest)
        self._adjacency[edge.source].append(edge)
        if edge.dest != edge.source:
            self._adjacency[edge.dest].append(edge)
        self._edge_count += 1

    def adj(self, vertex):
        """Return the list of edges incident to ``vertex``."""
        if vertex not in self._adjacency:
            raise KeyError(f"Unknown vertex {vertex}")
        return self._adjacency[vertex]

    def edges(self):
        """Return every distinct edge in the graph once."""
        seen = set()
        result = []
        for edge_list in self._adjacency.values():
            for edge in edge_list:
                if id(edge) not in seen:
                    seen.add(id(edge))
                    result.append(edge)
        return result

    def edges_between(self, a, b):
        """Return all edges directly connecting vertices ``a`` and ``b``."""
        return [edge for edge in self._adjacency.get(a, []) if edge.other(a) == b]
