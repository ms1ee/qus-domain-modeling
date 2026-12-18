"""Core graph data models for the subway network."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Station:
    """Descriptive information about a subway station."""

    name: str
    station_id: str
    station_number: int
    is_transfer_station: bool = False


@dataclass(frozen=True)
class Line:
    """A subway line, identified by its display name and a short code."""

    name: str
    line_code: str


class Edge:
    """A weighted, undirected connection between two stations.

    Attributes:
        source: Station number of one endpoint.
        dest: Station number of the other endpoint.
        distance: Physical distance in meters.
        line: Name of the subway line this connection belongs to.
    """

    __slots__ = ("source", "dest", "distance", "line")

    def __init__(self, source, dest, distance, line):
        distance = float(distance)
        if distance < 0:
            raise ValueError("edge distance must be non-negative")
        self.source = source
        self.dest = dest
        self.distance = distance
        self.line = str(line)

    @property
    def weight(self) -> float:
        """Base weight of the edge (equal to the distance in meters)."""
        return self.distance

    def other(self, node):
        """Return the endpoint opposite to ``node``.

        Raises:
            ValueError: If ``node`` is not an endpoint of this edge.
        """
        if node == self.source:
            return self.dest
        if node == self.dest:
            return self.source
        raise ValueError(f"node {node} is not an endpoint of this edge")

    def __repr__(self) -> str:
        return (
            f"Edge({self.source!r}, {self.dest!r}, "
            f"{self.distance!r}, {self.line!r})"
        )


class Graph:
    """Weighted undirected graph with adjacency lists.

    Nodes are station numbers assigned by the caller. The graph also keeps
    ``station_lines``, mapping station names to the lines serving them.
    """

    def __init__(self):
        self._adj = {}        # node -> list[Edge]
        self._edges = []      # every edge exactly once
        self.station_lines = {}  # station name -> list[str]

    def add_node(self, node) -> None:
        """Ensure ``node`` exists in the graph."""
        self._adj.setdefault(node, [])

    def has_node(self, node) -> bool:
        """Return True if ``node`` is part of the graph."""
        return node in self._adj

    def set_station_lines(self, station_name, lines) -> None:
        """Record the lines serving a station."""
        self.station_lines[station_name] = list(lines)

    def add_edge(self, edge: Edge) -> None:
        """Add an undirected edge, creating its endpoints if needed.

        Raises:
            ValueError: If the edge is a self-loop.
        """
        if edge.source == edge.dest:
            raise ValueError("self-loop edges are not supported")
        self.add_node(edge.source)
        self.add_node(edge.dest)
        self._adj[edge.source].append(edge)
        self._adj[edge.dest].append(edge)
        self._edges.append(edge)

    def adjacent(self, node):
        """Return the list of edges incident to ``node``.

        Raises:
            KeyError: If the node is not in the graph.
        """
        return self._adj[node]

    def nodes(self) -> list:
        """Return all node identifiers."""
        return list(self._adj.keys())

    def edges(self) -> list:
        """Return all edges (each undirected edge appears once)."""
        return list(self._edges)

    @property
    def node_count(self) -> int:
        return len(self._adj)

    @property
    def edge_count(self) -> int:
        return len(self._edges)
