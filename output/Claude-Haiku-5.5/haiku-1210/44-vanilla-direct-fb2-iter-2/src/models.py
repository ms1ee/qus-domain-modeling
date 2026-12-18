"""Graph data structures used to model the subway network.

Station numbers (integers) are assigned by the caller (see ``network.SubwayNetwork``)
and are used as vertex identifiers inside ``Graph``.
"""

from __future__ import annotations


class Edge:
    """A weighted, line-annotated connection between two stations.

    Attributes:
        source: station number of one endpoint.
        dest: station number of the other endpoint.
        distance: actual distance in meters (also exposed as ``weight``).
        line: name of the subway line operating this connection.
    """

    __slots__ = ("source", "dest", "distance", "line")

    def __init__(self, source, dest, distance, line):
        if distance < 0:
            raise ValueError(f"Edge distance must be non-negative, got {distance}")
        self.source = source
        self.dest = dest
        self.distance = distance
        self.line = line

    @property
    def weight(self):
        """Edge weight used by path algorithms (equal to the distance in meters)."""
        return self.distance

    def other(self, vertex):
        """Return the endpoint of this edge that is not ``vertex``."""
        if vertex == self.source:
            return self.dest
        if vertex == self.dest:
            return self.source
        raise ValueError(f"Vertex {vertex} is not an endpoint of {self!r}")

    def __repr__(self):
        return f"Edge({self.source}, {self.dest}, {self.distance}, {self.line!r})"


class Graph:
    """Weighted undirected graph stored as adjacency lists.

    Each edge object is shared by the adjacency lists of both endpoints, so
    updating an edge's distance is immediately visible from both sides.
    """

    def __init__(self):
        self._adj = {}
        # Station name -> list of line names that serve the station.
        self.station_lines = {}

    # ----- vertices -------------------------------------------------------
    def add_vertex(self, vertex):
        """Add a vertex if it does not already exist."""
        self._adj.setdefault(vertex, [])

    def has_vertex(self, vertex):
        return vertex in self._adj

    def vertices(self):
        """Return the list of all vertices."""
        return list(self._adj.keys())

    def num_vertices(self):
        return len(self._adj)

    def set_station_lines(self, station_name, lines):
        """Record the lines serving a station (by station name)."""
        self.station_lines[station_name] = list(lines)

    # ----- edges ----------------------------------------------------------
    def add_edge(self, edge):
        """Add an undirected edge, creating missing endpoints automatically."""
        if edge.source == edge.dest:
            raise ValueError("Self-loops are not allowed in the subway graph")
        self.add_vertex(edge.source)
        self.add_vertex(edge.dest)
        self._adj[edge.source].append(edge)
        self._adj[edge.dest].append(edge)

    def adj(self, vertex):
        """Return the list of edges incident to ``vertex`` (empty if unknown)."""
        return self._adj.get(vertex, [])

    def find_edge(self, a, b, line=None):
        """Return the edge between ``a`` and ``b`` (optionally on ``line``) or None."""
        for edge in self._adj.get(a, []):
            if edge.other(a) == b and (line is None or edge.line == line):
                return edge
        return None

    def edges(self):
        """Return every undirected edge exactly once."""
        result = []
        for vertex, incident in self._adj.items():
            for edge in incident:
                if edge.source == vertex:
                    result.append(edge)
        return result

    def num_edges(self):
        return len(self.edges())
