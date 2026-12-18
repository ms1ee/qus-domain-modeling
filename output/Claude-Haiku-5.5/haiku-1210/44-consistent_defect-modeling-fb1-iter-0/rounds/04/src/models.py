"""
Core graph data models for the subway network.

Station numbers (vertex identifiers) are assigned by the caller; the Graph
class only stores them and never generates them.
"""

import sys
from dataclasses import dataclass


@dataclass(frozen=True)
class Edge:
    """
    A directed, weighted connection between two stations.

    Attributes:
        source: Station number where the connection starts.
        dest: Station number where the connection ends.
        distance: Real distance between the stations in meters.
        line: Name of the subway line the connection belongs to.
    """

    source: str
    dest: str
    distance: int
    line: str

    @property
    def weight(self):
        """Edge weight used by shortest path algorithms (equals distance in meters)."""
        return self.distance


class Graph:
    """
    Weighted directed graph stored as adjacency lists.

    Each connection is usable only in the direction in which it is listed.
    Station names mapped to their lines are kept in ``station_lines`` so that
    transfer stations (stations with more than one line) can be identified.
    """

    def __init__(self):
        self._adjacency = {}          # station number -> list[Edge]
        self._edge_count = 0
        self.station_lines = {}       # station name -> list[str]

    # ----- vertex management -------------------------------------------------
    def add_vertex(self, vertex):
        """Ensure that a station number exists as a vertex of the graph."""
        self._adjacency.setdefault(vertex, [])

    def has_vertex(self, vertex):
        """Return True if the station number is a vertex of the graph."""
        return vertex in self._adjacency

    def vertices(self):
        """Return the list of all station numbers in the graph."""
        return list(self._adjacency.keys())

    def set_station_lines(self, station_name, lines):
        """Record the subway lines that serve a station (by station name)."""
        self.station_lines[station_name] = list(lines)

    def is_transfer_station(self, station_name):
        """Return True if the station is served by more than one line."""
        return len(self.station_lines.get(station_name, [])) > 1

    # ----- edge management ---------------------------------------------------
    def add_edge(self, edge):
        """Add a directed edge, creating its endpoint vertices if necessary."""
        self.add_vertex(edge.source)
        self.add_vertex(edge.dest)
        self._adjacency[edge.source].append(edge)
        self._edge_count += 1

    def adj(self, vertex):
        """Return the list of outgoing edges of a station number."""
        return self._adjacency.get(vertex, [])

    def edges(self):
        """Iterate over all edges of the graph."""
        for edge_list in self._adjacency.values():
            for edge in edge_list:
                yield edge

    # ----- statistics --------------------------------------------------------
    @property
    def vertex_count(self):
        """Number of vertices (stations) in the graph."""
        return len(self._adjacency)

    @property
    def edge_count(self):
        """Number of directed edges in the graph."""
        return self._edge_count

    def memory_usage_mb(self):
        """Estimate the memory used by the graph structure in megabytes."""
        total = sys.getsizeof(self._adjacency) + sys.getsizeof(self.station_lines)
        for key, edge_list in self._adjacency.items():
            total += sys.getsizeof(key) + sys.getsizeof(edge_list)
            for edge in edge_list:
                total += sys.getsizeof(edge) + sys.getsizeof(edge.__dict__)
        return total / (1024 * 1024)
