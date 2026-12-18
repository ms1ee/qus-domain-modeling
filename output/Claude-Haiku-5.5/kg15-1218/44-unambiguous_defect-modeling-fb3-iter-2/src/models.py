"""Core domain models: stations, lines, edges, the weighted undirected graph and queries."""

from dataclasses import dataclass, field


@dataclass
class Station:
    """A subway station with its internal identifier and official number."""

    id: int
    name: str
    number: str


@dataclass
class Line:
    """A subway line. Main lines are the lines required by the PRD coverage check."""

    name: str
    is_main_line: bool = False


class Edge:
    """A weighted connection between two station numbers.

    Attributes:
        source: station number at the origin of the edge.
        dest: station number at the destination of the edge.
        distance: physical distance in meters (also used as the edge weight).
        line: name of the subway line operating this connection.
    """

    __slots__ = ("source", "dest", "distance", "line")

    def __init__(self, source: int, dest: int, distance: float, line: str):
        if distance < 0:
            raise ValueError("Edge distance must be non-negative")
        self.source = source
        self.dest = dest
        self.distance = distance
        self.line = line

    @property
    def weight(self) -> float:
        """Edge weight used by path algorithms (equal to the distance in meters)."""
        return self.distance

    def __repr__(self) -> str:
        return f"Edge({self.source}->{self.dest}, {self.distance}m, {self.line!r})"


class Graph:
    """Weighted undirected graph built on adjacency lists.

    Station numbers are assigned by the caller. Each undirected edge is stored
    in the adjacency lists of both endpoints.
    """

    def __init__(self):
        self.adjacency_list: dict[int, list[Edge]] = {}
        self.station_lines: dict[str, list[str]] = {}
        self._edge_count = 0

    @property
    def vertex_count(self) -> int:
        """Number of stations (vertices) in the graph."""
        return len(self.adjacency_list)

    @property
    def edge_count(self) -> int:
        """Number of undirected edges in the graph."""
        return self._edge_count

    def add_vertex(self, vertex: int) -> None:
        """Ensure that a station number exists as a vertex."""
        self.adjacency_list.setdefault(vertex, [])

    def has_vertex(self, vertex: int) -> bool:
        """Return True if the station number is a vertex of the graph."""
        return vertex in self.adjacency_list

    def vertices(self) -> list[int]:
        """Return all station numbers in the graph."""
        return list(self.adjacency_list.keys())

    def set_station_lines(self, station_name: str, lines: list[str]) -> None:
        """Record the (de-duplicated, ordered) lines a station belongs to."""
        unique: list[str] = []
        for line in lines:
            if line not in unique:
                unique.append(line)
        self.station_lines[station_name] = unique

    def add_edge(self, edge: Edge) -> None:
        """Add an undirected edge between two stations."""
        if edge.source == edge.dest:
            raise ValueError("Self-loop edges are not allowed")
        self.add_vertex(edge.source)
        self.add_vertex(edge.dest)
        self.adjacency_list[edge.source].append(edge)
        self.adjacency_list[edge.dest].append(
            Edge(edge.dest, edge.source, edge.distance, edge.line)
        )
        self._edge_count += 1

    def neighbors(self, vertex: int) -> list[Edge]:
        """Return the outgoing edges of a station (empty list if unknown)."""
        return self.adjacency_list.get(vertex, [])

    def remove_edges_between(self, a: int, b: int, line: str | None = None) -> int:
        """Remove undirected edges between stations a and b.

        If line is given, only edges operated by that line are removed.
        Returns the number of undirected edges removed.
        """
        removed = 0
        for owner, other in ((a, b), (b, a)):
            current = self.adjacency_list.get(owner, [])
            kept = [
                e for e in current
                if not (e.dest == other and (line is None or e.line == line))
            ]
            if owner == a:
                removed = len(current) - len(kept)
            self.adjacency_list[owner] = kept
        self._edge_count -= removed
        return removed


@dataclass
class Query:
    """A validated user query for a path and fare calculation."""

    start_station: str
    end_station: str
    mode: str = "comprehensive"
    max_transfers: int | None = None
    preferred_lines: list[str] = field(default_factory=list)
