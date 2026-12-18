"""Graph data structures used to model the Beijing Subway network.

The subway network is modelled as a weighted undirected graph:

* vertices are station numbers (integers assigned by the caller, e.g. the
  data manager, not by :class:`Graph` itself);
* every :class:`Edge` carries the inter-station distance in meters (its
  ``weight``) and the name of the subway line the connection belongs to.

Undirected edges are stored as two directed adjacency entries so that path
search can traverse them in either direction.
"""

from __future__ import annotations

from typing import Dict, Iterable, List


class Edge:
    """A weighted connection between two station numbers on a subway line.

    Attributes:
        source: Station number of one endpoint.
        dest: Station number of the other endpoint.
        distance: Physical distance between the stations in meters.
        line: Name of the subway line that operates this connection.
    """

    __slots__ = ("source", "dest", "distance", "line")

    def __init__(self, source: int, dest: int, distance: int, line: str) -> None:
        if distance < 0:
            raise ValueError(f"Edge distance must be non-negative, got {distance}")
        self.source = source
        self.dest = dest
        self.distance = distance
        self.line = line

    @property
    def weight(self) -> int:
        """Edge weight used by shortest-path algorithms (distance in meters)."""
        return self.distance

    def other(self, vertex: int) -> int:
        """Return the endpoint of this edge that is not ``vertex``."""
        if vertex == self.source:
            return self.dest
        if vertex == self.dest:
            return self.source
        raise ValueError(f"Vertex {vertex} is not an endpoint of {self!r}")

    def __repr__(self) -> str:
        return f"Edge({self.source}, {self.dest}, {self.distance}, {self.line!r})"


class Graph:
    """Weighted undirected graph with adjacency lists.

    Besides the adjacency structure, the graph also keeps a mapping
    ``station_lines`` from station names to the list of lines serving them.
    """

    def __init__(self) -> None:
        self._adj: Dict[int, List[Edge]] = {}
        self._edges: List[Edge] = []
        # station name -> list of line names (filled by the data manager)
        self.station_lines: Dict[str, List[str]] = {}

    # ------------------------------------------------------------------
    # Vertex management
    # ------------------------------------------------------------------
    def add_node(self, vertex: int) -> None:
        """Add a vertex to the graph if it is not already present."""
        if vertex not in self._adj:
            self._adj[vertex] = []

    def has_node(self, vertex: int) -> bool:
        """Return True if ``vertex`` is a node of the graph."""
        return vertex in self._adj

    def nodes(self) -> List[int]:
        """Return all vertices of the graph."""
        return list(self._adj.keys())

    def vertex_count(self) -> int:
        """Number of vertices."""
        return len(self._adj)

    def edge_count(self) -> int:
        """Number of undirected edges."""
        return len(self._edges)

    def set_station_lines(self, station_name: str, lines: Iterable[str]) -> None:
        """Set the lines serving a station, removing duplicates but keeping order."""
        self.station_lines[station_name] = list(dict.fromkeys(lines))

    def get_station_lines(self, station_name: str) -> List[str]:
        """Return a copy of the lines serving a station (empty if unknown)."""
        return list(self.station_lines.get(station_name, []))

    # ------------------------------------------------------------------
    # Edge management
    # ------------------------------------------------------------------
    def add_edge(self, edge: Edge) -> None:
        """Add an undirected edge, creating its endpoints if necessary."""
        self.add_node(edge.source)
        self.add_node(edge.dest)
        self._adj[edge.source].append(edge)
        self._edges.append(edge)
        if edge.source != edge.dest:
            reverse = Edge(edge.dest, edge.source, edge.distance, edge.line)
            self._adj[edge.dest].append(reverse)

    def adjacent(self, vertex: int) -> List[Edge]:
        """Return the edges leaving ``vertex`` (empty list if unknown)."""
        return self._adj.get(vertex, [])

    def edges(self) -> List[Edge]:
        """Return every undirected edge exactly once."""
        return list(self._edges)

    def find_edges(self, a: int, b: int) -> List[Edge]:
        """Return all edges directly connecting vertices ``a`` and ``b``."""
        return [e for e in self._adj.get(a, []) if e.dest == b]

    def update_distance(self, a: int, b: int, distance: int, line: str | None = None) -> int:
        """Update the distance of the connection between ``a`` and ``b``.

        Both directions are updated. If ``line`` is given only connections on
        that line are changed. Returns the number of undirected edges updated.

        Raises:
            ValueError: If the distance is negative.
            KeyError: If no matching connection exists.
        """
        if distance < 0:
            raise ValueError(f"Distance must be non-negative, got {distance}")
        touched = 0
        for vertex, other in ((a, b), (b, a)):
            for edge in self._adj.get(vertex, []):
                if edge.dest == other and (line is None or edge.line == line):
                    edge.distance = distance
                    touched += 1
        if touched == 0:
            raise KeyError(f"No connection between {a} and {b}" + (f" on {line}" if line else ""))
        return touched // 2 if a != b else touched
