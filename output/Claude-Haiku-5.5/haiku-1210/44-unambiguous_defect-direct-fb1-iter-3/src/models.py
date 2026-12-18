"""Core graph data structures: weighted undirected graph and edges.

Station numbers (vertices) are integers assigned by the caller
(see ``network.SubwayNetwork``).
"""

from typing import Dict, List


class Edge:
    """An undirected weighted edge between two station numbers.

    Attributes:
        source: Station number of one endpoint.
        dest: Station number of the other endpoint.
        distance: Physical distance in meters (also used as the weight).
        line: Name of the subway line this connection belongs to.
    """

    __slots__ = ("source", "dest", "distance", "line")

    def __init__(self, source, dest, distance, line):
        if source == dest:
            raise ValueError("An edge cannot connect a station to itself")
        if distance < 0:
            raise ValueError("Edge distance cannot be negative")
        self.source = source
        self.dest = dest
        self.distance = distance
        self.line = line

    @property
    def weight(self):
        """Edge weight used by shortest path algorithms (equals distance)."""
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
        raise ValueError(f"Vertex {vertex} is not an endpoint of this edge")

    def __repr__(self):
        return f"Edge({self.source}, {self.dest}, {self.distance}, {self.line!r})"


class Graph:
    """Weighted undirected graph with adjacency lists.

    Attributes:
        station_lines: Mapping of station name -> list of line names it belongs to.
    """

    def __init__(self):
        self._adj: Dict[int, List[Edge]] = {}
        self._edges: List[Edge] = []
        self.station_lines: Dict[str, List[str]] = {}

    def add_vertex(self, vertex):
        """Add a vertex if it does not already exist."""
        self._adj.setdefault(vertex, [])

    def has_vertex(self, vertex):
        """Return True if the vertex exists in the graph."""
        return vertex in self._adj

    def vertices(self):
        """Return a list of all vertices."""
        return list(self._adj.keys())

    def adj(self, vertex):
        """Return the adjacency list of a vertex (treat as read-only)."""
        return self._adj.get(vertex, [])

    def add_edge(self, edge):
        """Add an undirected edge. The same Edge object is shared by both adjacency lists."""
        self.add_vertex(edge.source)
        self.add_vertex(edge.dest)
        self._adj[edge.source].append(edge)
        self._adj[edge.dest].append(edge)
        self._edges.append(edge)

    def edges(self):
        """Return a list of all edges (each undirected edge appears once)."""
        return list(self._edges)

    def edges_on_line(self, line):
        """Return all edges belonging to the given line name."""
        return [edge for edge in self._edges if edge.line == line]

    def set_station_lines(self, station_name, lines):
        """Set the line affiliation of a station (by name)."""
        self.station_lines[station_name] = list(lines)

    @property
    def num_vertices(self):
        return len(self._adj)

    @property
    def num_edges(self):
        return len(self._edges)
