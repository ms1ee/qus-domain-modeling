"""Graph data structures for the subway network.

The graph is a weighted undirected graph. Station numbers (vertices) are
integers assigned by the caller (see ``network.SubwayNetwork``).
"""

from __future__ import annotations

from typing import Iterator, Optional


class Edge:
    """An undirected, weighted connection between two stations.

    Attributes:
        source: Station number of one endpoint.
        dest: Station number of the other endpoint.
        weight: Edge weight, equal to the inter-station distance in meters.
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
        """Alias of ``weight`` (distance in meters)."""
        return self.weight

    @distance.setter
    def distance(self, value: int) -> None:
        self.weight = value

    def other(self, vertex: int) -> int:
        """Return the endpoint of this edge that is not ``vertex``."""
        if vertex == self.source:
            return self.dest
        if vertex == self.dest:
            return self.source
        raise ValueError(f"Vertex {vertex} is not an endpoint of this edge")

    def __repr__(self) -> str:
        return f"Edge({self.source}, {self.dest}, {self.weight}, {self.line!r})"


class Graph:
    """Weighted undirected graph with adjacency lists.

    Attributes:
        station_lines: Mapping from station name to the list of line names
            serving that station (transfer stations have several lines).
    """

    def __init__(self) -> None:
        self._adj: dict[int, list[Edge]] = {}
        self._edge_count = 0
        self.station_lines: dict[str, list[str]] = {}

    # ------------------------------------------------------------------
    # Vertex management
    # ------------------------------------------------------------------
    def add_vertex(self, vertex: int) -> None:
        """Add a vertex if it is not already present."""
        self._adj.setdefault(vertex, [])

    def has_vertex(self, vertex: int) -> bool:
        """Return True if the vertex exists in the graph."""
        return vertex in self._adj

    def vertices(self) -> list[int]:
        """Return all vertex numbers in ascending order."""
        return sorted(self._adj)

    def num_vertices(self) -> int:
        """Return the number of vertices."""
        return len(self._adj)

    def num_edges(self) -> int:
        """Return the number of undirected edges."""
        return self._edge_count

    def max_vertex(self) -> int:
        """Return the largest vertex number, or -1 for an empty graph."""
        return max(self._adj) if self._adj else -1

    # ------------------------------------------------------------------
    # Edge management
    # ------------------------------------------------------------------
    def add_edge(self, edge: Edge) -> None:
        """Add an undirected edge, creating missing endpoints automatically."""
        if edge.weight < 0:
            raise ValueError("Edge weight must be non-negative")
        self.add_vertex(edge.source)
        self.add_vertex(edge.dest)
        self._adj[edge.source].append(edge)
        if edge.dest != edge.source:
            self._adj[edge.dest].append(edge)
        self._edge_count += 1

    def adjacent(self, vertex: int) -> list[Edge]:
        """Return the list of edges incident to ``vertex``."""
        if vertex not in self._adj:
            raise KeyError(f"Vertex {vertex} is not in the graph")
        return self._adj[vertex]

    def neighbors(self, vertex: int) -> Iterator[tuple[int, Edge]]:
        """Yield ``(neighbor_vertex, edge)`` pairs for ``vertex``."""
        for edge in self.adjacent(vertex):
            yield edge.other(vertex), edge

    def edges(self) -> list[Edge]:
        """Return every undirected edge exactly once."""
        seen: set[int] = set()
        result: list[Edge] = []
        for edge_list in self._adj.values():
            for edge in edge_list:
                if id(edge) not in seen:
                    seen.add(id(edge))
                    result.append(edge)
        return result

    def update_edge_distance(
        self, u: int, v: int, distance: int, line: Optional[str] = None
    ) -> int:
        """Update the distance of every edge between ``u`` and ``v``.

        Args:
            u: First station number.
            v: Second station number.
            distance: New distance in meters.
            line: Optionally restrict the update to edges of this line.

        Returns:
            The number of edges updated.
        """
        if u not in self._adj:
            return 0
        updated = 0
        for edge in self._adj[u]:
            if edge.other(u) == v and (line is None or edge.line == line):
                edge.weight = distance
                updated += 1
        return updated

    # ------------------------------------------------------------------
    # Station line metadata
    # ------------------------------------------------------------------
    def set_station_lines(self, station_name: str, lines: list[str]) -> None:
        """Set the list of lines serving a station."""
        self.station_lines[station_name] = list(lines)

    def get_station_lines(self, station_name: str) -> list[str]:
        """Return a copy of the lines serving a station."""
        return list(self.station_lines.get(station_name, []))
