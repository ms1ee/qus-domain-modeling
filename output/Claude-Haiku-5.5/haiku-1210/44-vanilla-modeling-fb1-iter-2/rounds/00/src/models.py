"""Core domain models, helper functions and domain exceptions.

Contains the weighted undirected ``Graph`` (adjacency lists), the ``Edge``
record used for every connection between two stations, and the exception
hierarchy used by the rest of the system.
"""

from __future__ import annotations


class SubwayError(Exception):
    """Base class for all domain errors raised by the subway system."""


class StationNotFoundError(SubwayError):
    """Raised when a station name cannot be matched to an official station."""


class PathNotFoundError(SubwayError):
    """Raised when no route exists between two stations."""


class InvalidInputError(SubwayError):
    """Raised when user input is malformed or logically invalid."""


def normalize_name(name) -> str:
    """Normalize a station or line name for case/whitespace-insensitive comparison.

    Args:
        name: Any value; ``None`` becomes an empty string.

    Returns:
        str: Trimmed, whitespace-collapsed, case-folded text.
    """
    if name is None:
        return ""
    text = str(name).replace("\u3000", " ")
    return " ".join(text.split()).casefold()


class Edge:
    """A weighted connection between two stations on one subway line.

    Attributes:
        source: Station number of one endpoint.
        dest: Station number of the other endpoint.
        distance: Physical distance in meters (also used as the edge weight).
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
        """Edge weight used by shortest-path search (the distance in meters)."""
        return self.distance

    def other(self, vertex):
        """Return the endpoint opposite to ``vertex``.

        Raises:
            ValueError: If ``vertex`` is not an endpoint of this edge.
        """
        if vertex == self.source:
            return self.dest
        if vertex == self.dest:
            return self.source
        raise ValueError(f"Vertex {vertex} is not an endpoint of edge {self!r}")

    def __repr__(self):
        return f"Edge({self.source}, {self.dest}, {self.distance}, {self.line!r})"


class Graph:
    """Weighted undirected graph of subway stations.

    Station numbers (vertices) are assigned by the caller. Each edge is stored
    in the adjacency lists of both endpoints.

    Attributes:
        adj: dict mapping station number -> list of incident ``Edge`` objects.
        station_lines: dict mapping station name -> list of line names.
    """

    def __init__(self):
        self.adj = {}
        self.station_lines = {}
        self._edge_count = 0

    def set_station_lines(self, station_name, lines):
        """Record the subway lines serving a station.

        Args:
            station_name: Official station name.
            lines: Iterable of line names.
        """
        self.station_lines[station_name] = list(lines)

    def add_vertex(self, vertex):
        """Ensure a station number exists in the graph."""
        self.adj.setdefault(vertex, [])

    def add_edge(self, edge):
        """Add an undirected edge between two stations.

        Raises:
            ValueError: If the edge is a self-loop.
        """
        if edge.source == edge.dest:
            raise ValueError("Self-loop edges are not allowed")
        self.add_vertex(edge.source)
        self.add_vertex(edge.dest)
        self.adj[edge.source].append(edge)
        self.adj[edge.dest].append(edge)
        self._edge_count += 1

    def neighbors(self, vertex):
        """Return the list of edges incident to ``vertex`` (empty if unknown)."""
        return self.adj.get(vertex, [])

    def vertices(self):
        """Return the list of station numbers in the graph."""
        return list(self.adj.keys())

    def edges(self):
        """Return every undirected edge exactly once."""
        seen = set()
        result = []
        for edge_list in self.adj.values():
            for edge in edge_list:
                if id(edge) not in seen:
                    seen.add(id(edge))
                    result.append(edge)
        return result

    @property
    def node_count(self):
        """Number of stations (vertices)."""
        return len(self.adj)

    @property
    def edge_count(self):
        """Number of undirected edges."""
        return self._edge_count
