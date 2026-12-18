"""Graph data structures used to model the Beijing Subway network.

Stations are vertices identified by integer station numbers. The caller
(see ``subway_network.SubwayNetwork``) assigns those numbers. Edges are
undirected, weighted by the physical distance in meters, and carry the name
of the subway line they belong to.
"""

from typing import Dict, Iterable, List, Optional


class Edge:
    """An undirected weighted connection between two adjacent stations.

    Attributes:
        source: Station number of the origin end.
        dest: Station number of the destination end.
        distance: Actual distance in meters (also exposed as ``weight``).
        line: Name of the subway line the connection belongs to.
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
        """Edge weight used by path algorithms (the distance in meters)."""
        return self.distance

    def reverse(self) -> "Edge":
        """Return a new edge pointing in the opposite direction."""
        return Edge(self.dest, self.source, self.distance, self.line)

    def __repr__(self) -> str:
        return f"Edge({self.source!r}, {self.dest!r}, {self.distance!r}, {self.line!r})"


class Graph:
    """Weighted undirected graph stored as adjacency lists.

    The adjacency structure ``adj`` maps each station number to a dictionary
    of neighbouring station numbers and the edge that connects them. Using a
    dictionary keyed by neighbour makes distance updates and duplicate
    detection O(1).

    Attributes:
        adj: Adjacency lists, ``adj[u][v]`` is the ``Edge`` from u to v.
        station_lines: Mapping from station name to the lines serving it.
    """

    def __init__(self) -> None:
        self.adj: Dict[int, Dict[int, Edge]] = {}
        self.station_lines: Dict[str, List[str]] = {}

    # ----- vertex management -------------------------------------------------
    def add_vertex(self, vertex: int) -> None:
        """Ensure a station number exists in the graph."""
        self.adj.setdefault(vertex, {})

    def has_vertex(self, vertex: int) -> bool:
        """Return True if the station number is part of the graph."""
        return vertex in self.adj

    def vertices(self) -> List[int]:
        """Return all station numbers in insertion order."""
        return list(self.adj.keys())

    def vertex_count(self) -> int:
        """Return the number of stations in the graph."""
        return len(self.adj)

    def edge_count(self) -> int:
        """Return the number of undirected edges in the graph."""
        return sum(len(neighbours) for neighbours in self.adj.values()) // 2

    def set_station_lines(self, station_name: str, lines: Iterable[str]) -> None:
        """Record the subway lines serving a station, removing duplicates."""
        unique: List[str] = []
        for line in lines:
            if line not in unique:
                unique.append(line)
        self.station_lines[station_name] = unique

    # ----- edge management ---------------------------------------------------
    def add_edge(self, edge: Edge) -> None:
        """Add an undirected edge. An existing edge between the same pair is replaced.

        Raises:
            ValueError: If the edge is a self-loop.
        """
        if edge.source == edge.dest:
            raise ValueError("Self-loops are not allowed in the subway graph")
        self.add_vertex(edge.source)
        self.add_vertex(edge.dest)
        self.adj[edge.source][edge.dest] = edge
        self.adj[edge.dest][edge.source] = edge.reverse()

    def get_edge(self, source: int, dest: int) -> Optional[Edge]:
        """Return the edge from source to dest, or None if absent."""
        return self.adj.get(source, {}).get(dest)

    def neighbors(self, vertex: int) -> List[Edge]:
        """Return the outgoing edges of a station (empty list if unknown)."""
        return list(self.adj.get(vertex, {}).values())

    def update_distance(self, source: int, dest: int, distance: int) -> bool:
        """Update the distance of an existing connection in both directions.

        Returns:
            True if the connection existed and was updated, otherwise False.
        """
        if distance < 0:
            raise ValueError(f"Edge distance must be non-negative, got {distance}")
        forward = self.get_edge(source, dest)
        backward = self.get_edge(dest, source)
        if forward is None or backward is None:
            return False
        forward.distance = distance
        backward.distance = distance
        return True

    def lines_at(self, vertex: int) -> List[str]:
        """Return the unique line names of all connections incident to a station."""
        lines: List[str] = []
        for edge in self.adj.get(vertex, {}).values():
            if edge.line not in lines:
                lines.append(edge.line)
        return lines
