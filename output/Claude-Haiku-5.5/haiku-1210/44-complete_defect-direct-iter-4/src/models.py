"""Graph data structures for the subway network.

Station numbers (vertices) are assigned by the caller (see network.py);
the Graph itself only stores adjacency information and station-to-line
affiliations keyed by station name.
"""

from __future__ import annotations

import re
from typing import Iterable


def normalize_line_name(name: str) -> str:
    """Return a canonical form of a line name for loose comparison.

    Examples: "Line 1", "1号线", "1" all map to "line1";
    "Changping Line" maps to "changpingline".
    """
    text = re.sub(r"\s+", "", str(name)).lower()
    if re.fullmatch(r"(line)?\d+(号线)?", text):
        digits = re.search(r"\d+", text)
        return f"line{digits.group(0)}" if digits else text
    return text


class Edge:
    """A weighted, undirected connection between two stations on one line.

    Attributes:
        source: Station number of one endpoint.
        dest: Station number of the other endpoint.
        distance: Actual distance in meters (also exposed as ``weight``).
        line: Name of the subway line this connection belongs to.
    """

    __slots__ = ("source", "dest", "distance", "line")

    def __init__(self, source: int, dest: int, distance: int, line: str) -> None:
        if source == dest:
            raise ValueError("self-loop edges are not allowed")
        distance_value = int(distance)
        if distance_value <= 0:
            raise ValueError("edge distance must be a positive number of meters")
        self.source = source
        self.dest = dest
        self.distance = distance_value
        self.line = str(line)

    @property
    def weight(self) -> int:
        """Edge weight used by shortest-path search (equal to the distance)."""
        return self.distance

    def other(self, vertex: int) -> int:
        """Return the endpoint opposite to ``vertex``.

        Raises:
            ValueError: If ``vertex`` is not an endpoint of this edge.
        """
        if vertex == self.source:
            return self.dest
        if vertex == self.dest:
            return self.source
        raise ValueError(f"vertex {vertex} is not incident to this edge")

    def __repr__(self) -> str:
        return f"Edge({self.source}, {self.dest}, {self.distance}, {self.line!r})"


class Graph:
    """Weighted undirected graph with adjacency lists.

    Attributes:
        station_lines: Mapping of station name to the list of line names it belongs to.
    """

    def __init__(self) -> None:
        self._adj: dict[int, list[Edge]] = {}
        self.station_lines: dict[str, list[str]] = {}

    def set_station_lines(self, station_name: str, lines: Iterable[str]) -> None:
        """Record the lines a station belongs to (duplicates removed, order kept)."""
        unique: list[str] = []
        for line in lines:
            text = str(line)
            if text not in unique:
                unique.append(text)
        self.station_lines[station_name] = unique

    def add_vertex(self, vertex: int) -> None:
        """Ensure a vertex exists in the graph."""
        self._adj.setdefault(vertex, [])

    def has_vertex(self, vertex: int) -> bool:
        """Return True if the vertex exists."""
        return vertex in self._adj

    def vertices(self) -> list[int]:
        """Return all vertex numbers."""
        return list(self._adj)

    def adj(self, vertex: int) -> list[Edge]:
        """Return the list of edges incident to ``vertex`` (empty if unknown)."""
        return self._adj.get(vertex, [])

    def add_edge(self, edge: Edge) -> None:
        """Add an undirected edge, creating endpoint vertices if needed."""
        self.add_vertex(edge.source)
        self.add_vertex(edge.dest)
        self._adj[edge.source].append(edge)
        self._adj[edge.dest].append(edge)

    def edges(self) -> list[Edge]:
        """Return every edge exactly once."""
        result: list[Edge] = []
        for vertex, incident in self._adj.items():
            for edge in incident:
                if edge.source == vertex:
                    result.append(edge)
        return result

    def num_vertices(self) -> int:
        """Return the number of vertices."""
        return len(self._adj)

    def num_edges(self) -> int:
        """Return the number of edges."""
        return len(self.edges())

    def remove_edges_between(self, u: int, v: int) -> int:
        """Remove all edges joining ``u`` and ``v``; return how many were removed."""
        removed = sum(1 for edge in self._adj.get(u, []) if edge.other(u) == v)
        for vertex in (u, v):
            self._adj[vertex] = [
                edge
                for edge in self._adj.get(vertex, [])
                if not ((edge.source == u and edge.dest == v) or (edge.source == v and edge.dest == u))
            ]
        return removed
