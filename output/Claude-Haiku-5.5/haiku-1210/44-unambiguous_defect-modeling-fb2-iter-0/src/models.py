"""Core graph model classes for the Beijing Subway network."""
from __future__ import annotations

import sys
from typing import Dict, Iterable, List


def _unique(items: Iterable[str]) -> List[str]:
    """Return the items in their original order without duplicates."""
    result: List[str] = []
    for item in items:
        if item not in result:
            result.append(item)
    return result


class Station:
    """A subway station identified by a numeric node number."""

    __slots__ = ("station_number", "name", "lines")

    def __init__(self, station_number: int, name: str, lines: Iterable[str] = ()) -> None:
        self.station_number = int(station_number)
        self.name = name
        self.lines: List[str] = _unique(lines)

    @property
    def is_transfer_station(self) -> bool:
        """A station served by more than one line is a transfer station."""
        return len(self.lines) > 1


class Line:
    """A subway line together with its station names."""

    def __init__(self, name: str, station_names: Iterable[str] = ()) -> None:
        self.name = name
        self.station_names: List[str] = list(station_names)

    @property
    def station_count(self) -> int:
        return len(self.station_names)


class Edge:
    """An undirected weighted connection between two adjacent stations.

    Attributes:
        source: Station number of one endpoint.
        dest: Station number of the other endpoint.
        distance: Actual distance between the stations in meters.
        line: Name of the line operating this connection.
    """

    __slots__ = ("source", "dest", "distance", "line")

    def __init__(self, source: int, dest: int, distance: float, line: str) -> None:
        if source == dest:
            raise ValueError("self-loops are not allowed in the subway graph")
        if distance < 0:
            raise ValueError("edge distance must be non-negative")
        self.source = source
        self.dest = dest
        self.distance = distance
        self.line = line

    @property
    def weight(self) -> float:
        """Edge weight used by path algorithms (equal to the distance in meters)."""
        return self.distance

    def other(self, vertex: int) -> int:
        """Return the endpoint opposite to ``vertex``."""
        if vertex == self.source:
            return self.dest
        if vertex == self.dest:
            return self.source
        raise ValueError(f"vertex {vertex} is not an endpoint of this edge")

    def __repr__(self) -> str:
        return (f"Edge({self.source}, {self.dest}, "
                f"distance={self.distance}, line={self.line!r})")


class Graph:
    """Weighted undirected graph stored as adjacency lists.

    Station numbers are supplied by the caller. The graph also keeps a
    mapping from station names to the lines serving them.
    """

    def __init__(self) -> None:
        self._adj: Dict[int, List[Edge]] = {}
        self._edges: List[Edge] = []
        self.station_lines: Dict[str, List[str]] = {}

    def set_station_lines(self, station_name: str, lines: Iterable[str]) -> None:
        """Record the lines serving a station (replaces any previous value)."""
        self.station_lines[station_name] = _unique(lines)

    def add_node(self, station_number: int) -> None:
        """Ensure a node exists in the graph."""
        self._adj.setdefault(int(station_number), [])

    def has_node(self, station_number: int) -> bool:
        return station_number in self._adj

    def add_edge(self, edge: Edge) -> None:
        """Add an undirected edge, creating its endpoints if needed."""
        self.add_node(edge.source)
        self.add_node(edge.dest)
        self._adj[edge.source].append(edge)
        self._adj[edge.dest].append(edge)
        self._edges.append(edge)

    def adj(self, station_number: int) -> List[Edge]:
        """Return the edges incident to a node (do not modify the list)."""
        return self._adj.get(station_number, [])

    def nodes(self) -> List[int]:
        """Return all node numbers in ascending order."""
        return sorted(self._adj)

    def edges(self) -> List[Edge]:
        """Return a copy of the list of all edges."""
        return list(self._edges)

    @property
    def node_count(self) -> int:
        return len(self._adj)

    @property
    def edge_count(self) -> int:
        return len(self._edges)

    @property
    def memory_usage_mb(self) -> float:
        """Rough estimate of the memory used by the graph structure, in MB."""
        total = sys.getsizeof(self._adj)
        for number, edges in self._adj.items():
            total += sys.getsizeof(number) + sys.getsizeof(edges)
        for edge in self._edges:
            total += sys.getsizeof(edge)
        for name, lines in self.station_lines.items():
            total += sys.getsizeof(name) + sys.getsizeof(lines)
        return total / (1024.0 * 1024.0)
