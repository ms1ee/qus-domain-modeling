"""
Graph data model for the Beijing Subway network.

Stations are identified by integer numbers assigned by the caller (see
``network.SubwayNetwork``). The graph is an undirected weighted graph stored
as adjacency lists.
"""

import re

_LINE_NUMBER_PATTERN = re.compile(r"\d+")

# Chinese / alternative names of non-numbered lines mapped to canonical keys.
_LINE_ALIASES = {
    "昌平线": "changpingline",
    "亦庄线": "yizhuangline",
    "房山线": "fangshanline",
    "首都机场线": "airportline",
    "机场线": "airportline",
}


def normalize_line_name(name):
    """
    Return a canonical comparison key for a subway line name.

    Examples: "Line 1", "1号线" and "line1" all map to "line1";
    "Airport Line" and "首都机场线" both map to "airportline".

    Args:
        name: Raw line name.

    Returns:
        str: Canonical key used for comparisons.
    """
    compact = re.sub(r"\s+", "", str(name)).lower()
    if compact in _LINE_ALIASES:
        return _LINE_ALIASES[compact]
    numbers = _LINE_NUMBER_PATTERN.findall(compact)
    if len(numbers) == 1:
        return "line" + str(int(numbers[0]))
    return compact


class Edge:
    """
    A weighted, undirected connection between two stations.

    Attributes:
        source: Station number of one endpoint.
        dest: Station number of the other endpoint.
        distance: Physical distance between the stations in meters.
        line: Name of the subway line this connection belongs to.
        weight: Alias of ``distance`` used by the shortest path algorithm.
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

    def other(self, vertex):
        """
        Return the endpoint opposite to ``vertex``.

        Raises:
            ValueError: If ``vertex`` is not an endpoint of this edge.
        """
        if vertex == self.source:
            return self.dest
        if vertex == self.dest:
            return self.source
        raise ValueError(f"Vertex {vertex} is not an endpoint of this edge")

    def __repr__(self):
        return (f"Edge({self.source}, {self.dest}, "
                f"distance={self.distance}, line={self.line!r})")


class Graph:
    """
    Weighted undirected graph with adjacency lists.

    Station numbers (vertices) are assigned by the caller. The graph also keeps
    a mapping from station names to the lines they belong to, which is used for
    transfer detection and reporting.

    Attributes:
        station_lines: dict mapping station name -> list of line names.
    """

    def __init__(self):
        self._adj = {}
        self.station_lines = {}

    def add_vertex(self, vertex):
        """Add a vertex if it does not exist yet."""
        self._adj.setdefault(vertex, [])

    def has_vertex(self, vertex):
        """Return True if the vertex exists in the graph."""
        return vertex in self._adj

    def vertices(self):
        """Return the list of all vertices."""
        return list(self._adj.keys())

    def num_vertices(self):
        """Return the number of vertices."""
        return len(self._adj)

    def set_station_lines(self, station_name, lines):
        """Set the list of lines a station belongs to."""
        self.station_lines[station_name] = list(lines)

    def add_edge(self, edge):
        """
        Add an undirected edge between its two endpoints.

        Raises:
            ValueError: If the edge is a self loop.
        """
        if edge.source == edge.dest:
            raise ValueError("Self loops are not allowed")
        self.add_vertex(edge.source)
        self.add_vertex(edge.dest)
        self._adj[edge.source].append(edge)
        self._adj[edge.dest].append(edge)

    def adj(self, vertex):
        """Return the list of edges incident to ``vertex``."""
        return self._adj.get(vertex, [])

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

    def num_edges(self):
        """Return the number of distinct edges."""
        return len(self.edges())

    def get_edges_between(self, a, b):
        """Return all edges connecting vertices ``a`` and ``b``."""
        return [edge for edge in self._adj.get(a, []) if edge.other(a) == b]
