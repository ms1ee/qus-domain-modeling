"""Core data models: exception types, weighted edges and the undirected graph.

The Graph class does not assign station numbers itself; the caller
(see ``network.SubwayNetwork``) is responsible for numbering stations.
"""

from __future__ import annotations

import math


class SubwayError(Exception):
    """Base class for all application-specific errors."""


class StationNotFoundError(SubwayError):
    """Raised when a station name or station number is not in the network."""


class NoRouteError(SubwayError):
    """Raised when no path satisfies the query constraints."""


class InvalidInputError(SubwayError):
    """Raised when user input or caller-supplied arguments are invalid."""


class Edge:
    """An undirected, weighted connection between two adjacent stations.

    Attributes:
        source: station number of one endpoint.
        dest: station number of the other endpoint.
        distance: physical distance in meters (also used as the edge weight).
        line: name of the subway line this connection belongs to.
    """

    __slots__ = ("source", "dest", "distance", "line")

    def __init__(self, source, dest, distance, line):
        if isinstance(distance, bool) or not isinstance(distance, (int, float)):
            raise TypeError("distance must be a number of meters")
        if math.isnan(distance) or math.isinf(distance) or distance < 0:
            raise ValueError(f"invalid distance: {distance!r}")
        self.source = source
        self.dest = dest
        self.distance = distance
        self.line = line

    @property
    def weight(self):
        """Edge weight used by shortest path algorithms (equal to distance)."""
        return self.distance

    def other(self, station):
        """Return the endpoint of this edge that is not ``station``."""
        if station == self.source:
            return self.dest
        if station == self.dest:
            return self.source
        raise ValueError(f"station {station!r} is not an endpoint of {self!r}")

    def __repr__(self):
        return f"Edge({self.source!r}, {self.dest!r}, {self.distance!r}, {self.line!r})"


class Graph:
    """Weighted undirected graph of subway stations.

    Attributes:
        graph: adjacency dictionary, station number -> list of incident Edge objects.
        station_lines: station name -> list of line names serving the station.
    """

    def __init__(self):
        self.graph = {}
        self.station_lines = {}
        self._edges = []

    # ----- vertices -------------------------------------------------------
    def add_vertex(self, station_number):
        """Ensure a vertex exists in the graph."""
        self.graph.setdefault(station_number, [])

    def has_vertex(self, station_number):
        return station_number in self.graph

    def vertices(self):
        """Return a list of all station numbers."""
        return list(self.graph.keys())

    def num_vertices(self):
        return len(self.graph)

    def set_station_lines(self, station_name, lines):
        """Set the (de-duplicated, order-preserving) lines serving a station."""
        unique = []
        for line in lines:
            if line not in unique:
                unique.append(line)
        self.station_lines[station_name] = unique

    # ----- edges ----------------------------------------------------------
    def add_edge(self, edge):
        """Add an undirected edge to the graph."""
        self.add_vertex(edge.source)
        self.add_vertex(edge.dest)
        self.graph[edge.source].append(edge)
        if edge.dest != edge.source:
            self.graph[edge.dest].append(edge)
        self._edges.append(edge)

    def adj(self, station_number):
        """Return the list of edges incident to a station (empty if unknown)."""
        return self.graph.get(station_number, [])

    def edges(self):
        """Return a list of all edges (each undirected edge appears once)."""
        return list(self._edges)

    def num_edges(self):
        return len(self._edges)

    def edges_between(self, a, b):
        """Return all edges joining stations ``a`` and ``b``."""
        return [e for e in self.adj(a) if e.other(a) == b]

    def update_distance(self, a, b, distance, line=None):
        """Update the distance of edges joining ``a`` and ``b``.

        If ``line`` is given, only edges on that line are updated.
        Returns the number of edges that were updated.
        """
        count = 0
        for edge in self.edges_between(a, b):
            if line is None or edge.line == line:
                edge.distance = distance
                count += 1
        return count

    def remove_edges_between(self, a, b, line=None):
        """Remove edges joining ``a`` and ``b`` (optionally only one line).

        Returns the number of removed edges.
        """
        targets = [e for e in self.edges_between(a, b) if line is None or e.line == line]
        for edge in targets:
            self.graph[edge.source].remove(edge)
            if edge.dest != edge.source:
                self.graph[edge.dest].remove(edge)
            self._edges.remove(edge)
        return len(targets)
