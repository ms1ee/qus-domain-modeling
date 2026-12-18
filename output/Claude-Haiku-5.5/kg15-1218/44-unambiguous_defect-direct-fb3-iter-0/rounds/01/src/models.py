"""Graph data structures used to model the subway network.

The graph is a weighted undirected graph. Vertices are station numbers
(integers assigned by the caller, see ``network.SubwayNetwork``) and each
edge carries the inter-station distance in meters and the line it belongs to.
"""

from __future__ import annotations

from typing import Dict, List


class Edge:
    """An undirected weighted edge between two stations on one subway line.

    Attributes:
        source: Station number of one endpoint.
        dest: Station number of the other endpoint.
        distance: Physical distance between the stations in meters.
        line: Name of the subway line the connection belongs to.
    """

    __slots__ = ("source", "dest", "distance", "line")

    def __init__(self, source: int, dest: int, distance: int, line: str) -> None:
        if distance < 0:
            raise ValueError("Edge distance must be non-negative")
        self.source = source
        self.dest = dest
        self.distance = distance
        self.line = line

    @property
    def weight(self) -> int:
        """Base weight of the edge (equal to the distance in meters)."""
        return self.distance

    @weight.setter
    def weight(self, value: int) -> None:
        if value < 0:
            raise ValueError("Edge weight must be non-negative")
        self.distance = value

    def other(self, node: int) -> int:
        """Return the endpoint opposite to ``node``.

        Raises:
            ValueError: If ``node`` is not an endpoint of this edge.
        """
        if node == self.source:
            return self.dest
        if node == self.dest:
            return self.source
        raise ValueError(f"Node {node} is not an endpoint of this edge")

    def __repr__(self) -> str:
        return (
            f"Edge({self.source}, {self.dest}, distance={self.distance}, "
            f"line={self.line!r})"
        )


class Graph:
    """Weighted undirected graph with adjacency lists.

    Besides the topology, the graph keeps ``station_lines``, a mapping from
    station name to the list of lines serving that station. A station served
    by more than one line is a transfer (interchange) station.
    """

    def __init__(self) -> None:
        self._adj: Dict[int, List[Edge]] = {}
        self._edges: List[Edge] = []
        self.station_lines: Dict[str, List[str]] = {}

    # ----- vertex management -------------------------------------------------
    def add_vertex(self, v: int) -> None:
        """Add vertex ``v`` if it is not already present."""
        self._adj.setdefault(v, [])

    def has_vertex(self, v: int) -> bool:
        """Return True if vertex ``v`` exists in the graph."""
        return v in self._adj

    def vertices(self) -> List[int]:
        """Return the list of vertices."""
        return list(self._adj.keys())

    @property
    def num_vertices(self) -> int:
        """Number of vertices in the graph."""
        return len(self._adj)

    # ----- edge management ---------------------------------------------------
    def add_edge(self, edge: Edge) -> None:
        """Add an undirected edge, registering it in both adjacency lists."""
        self.add_vertex(edge.source)
        self.add_vertex(edge.dest)
        self._adj[edge.source].append(edge)
        if edge.dest != edge.source:
            self._adj[edge.dest].append(edge)
        self._edges.append(edge)

    def adj(self, v: int) -> List[Edge]:
        """Return the edges incident to vertex ``v``."""
        return self._adj.get(v, [])

    def neighbors(self, v: int) -> List[int]:
        """Return the neighbouring vertices of ``v``."""
        return [edge.other(v) for edge in self.adj(v)]

    def edges_between(self, a: int, b: int) -> List[Edge]:
        """Return all edges directly connecting vertices ``a`` and ``b``."""
        return [edge for edge in self.adj(a) if edge.other(a) == b]

    def edges(self) -> List[Edge]:
        """Return a copy of the list of all edges."""
        return list(self._edges)

    @property
    def num_edges(self) -> int:
        """Number of edges in the graph."""
        return len(self._edges)

    # ----- station line information -----------------------------------------
    def set_station_lines(self, name: str, lines: List[str]) -> None:
        """Set the lines serving station ``name``."""
        self.station_lines[name] = list(lines)

    def get_station_lines(self, name: str) -> List[str]:
        """Return a copy of the lines serving station ``name``."""
        return list(self.station_lines.get(name, []))

    def is_transfer_station(self, name: str) -> bool:
        """Return True if the station is served by more than one line."""
        return len(self.station_lines.get(name, [])) > 1
