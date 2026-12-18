"""Graph data structures used to model the subway network.

Station numbers (integers) are assigned by the caller (see ``network.py``);
the ``Graph`` only manages vertices identified by those numbers.
"""

from __future__ import annotations

from typing import Dict, Iterator, List


class Edge:
    """A weighted, line-labelled connection between two stations.

    Attributes:
        source: Station number of the origin end.
        dest: Station number of the destination end.
        weight: Travel distance in meters (identical to ``distance``).
        line: Name of the subway line this connection belongs to.
    """

    __slots__ = ("source", "dest", "weight", "line")

    def __init__(self, source: int, dest: int, distance: int, line: str) -> None:
        self.source = source
        self.dest = dest
        self.weight = distance
        self.line = line

    @property
    def distance(self) -> int:
        """Distance in meters (alias of ``weight``)."""
        return self.weight

    def __repr__(self) -> str:
        return f"Edge({self.source}, {self.dest}, {self.weight}, {self.line!r})"


class Graph:
    """Weighted undirected graph stored as adjacency lists.

    Every undirected connection is stored as two directed ``Edge`` objects
    (one in each endpoint's adjacency list), so neighbour iteration is simple
    and fast.

    Attributes:
        station_lines: Mapping from station name to the list of line names
            serving that station.
    """

    def __init__(self) -> None:
        self._adj: Dict[int, List[Edge]] = {}
        self.station_lines: Dict[str, List[str]] = {}

    # ------------------------------------------------------------------ #
    # Vertex management
    # ------------------------------------------------------------------ #
    def add_vertex(self, v: int) -> None:
        """Ensure vertex ``v`` exists in the graph."""
        self._adj.setdefault(v, [])

    def has_vertex(self, v: int) -> bool:
        """Return True if vertex ``v`` exists."""
        return v in self._adj

    def vertices(self) -> List[int]:
        """Return all vertex numbers."""
        return list(self._adj.keys())

    def num_vertices(self) -> int:
        """Return the number of vertices."""
        return len(self._adj)

    def set_station_lines(self, station_name: str, lines: List[str]) -> None:
        """Set the (de-duplicated, order-preserving) line list of a station."""
        self.station_lines[station_name] = list(dict.fromkeys(lines))

    def get_station_lines(self, station_name: str) -> List[str]:
        """Return a copy of the line list of a station (empty if unknown)."""
        return list(self.station_lines.get(station_name, []))

    # ------------------------------------------------------------------ #
    # Edge management
    # ------------------------------------------------------------------ #
    def add_edge(self, edge: Edge) -> None:
        """Add an undirected edge, storing it in both adjacency lists."""
        self.add_vertex(edge.source)
        self.add_vertex(edge.dest)
        self._adj[edge.source].append(edge)
        self._adj[edge.dest].append(
            Edge(edge.dest, edge.source, edge.weight, edge.line)
        )

    def adj(self, v: int) -> List[Edge]:
        """Return the adjacency list (directed edges leaving ``v``).

        Returns an empty list for unknown or isolated vertices.
        """
        return self._adj.get(v, [])

    def has_edge(self, a: int, b: int) -> bool:
        """Return True if at least one connection links ``a`` and ``b``."""
        if a not in self._adj:
            return False
        return any(e.dest == b for e in self._adj[a])

    def update_edge_weight(self, a: int, b: int, weight: int) -> int:
        """Update the distance of all connections between ``a`` and ``b``.

        Returns:
            The number of undirected connections updated (0 if none exist).
        """
        updated = 0
        for edge in self._adj.get(a, []):
            if edge.dest == b:
                edge.weight = weight
                updated += 1
        for edge in self._adj.get(b, []):
            if edge.dest == a:
                edge.weight = weight
        return updated

    def edges(self) -> Iterator[Edge]:
        """Yield each undirected edge once (the copy with source < dest)."""
        for edge_list in self._adj.values():
            for edge in edge_list:
                if edge.source < edge.dest:
                    yield edge

    def num_edges(self) -> int:
        """Return the number of undirected edges."""
        return sum(1 for _ in self.edges())
