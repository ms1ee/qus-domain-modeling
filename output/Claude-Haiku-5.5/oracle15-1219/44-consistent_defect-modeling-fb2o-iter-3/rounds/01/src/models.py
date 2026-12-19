"""
Core data models: stations, directed weighted edges and the graph container.

The graph is a weighted directed graph. Every connection is stored only in the
direction in which it is listed in the dataset. Station numbers are assigned by
the caller (see ``network.py``), not by the graph itself.
"""

from dataclasses import dataclass, field


@dataclass
class Station:
    """A subway station with its number, official name and served lines."""

    station_number: int
    name: str
    lines: list = field(default_factory=list)

    @property
    def is_transfer_station(self) -> bool:
        """A station served by two or more lines is a transfer station."""
        return len(self.lines) >= 2


class Edge:
    """
    A directed connection between two station numbers.

    Attributes:
        source: Station number of the origin.
        dest: Station number of the destination.
        distance: Actual distance in meters (used as the edge weight).
        line: Name of the subway line operating this connection.
    """

    __slots__ = ("source", "dest", "distance", "line")

    def __init__(self, source, dest, distance, line):
        self.source = int(source)
        self.dest = int(dest)
        self.distance = float(distance)
        self.line = str(line)

    @property
    def weight(self) -> float:
        """Edge weight, equal to the distance in meters."""
        return self.distance

    def __repr__(self) -> str:
        return f"Edge({self.source}->{self.dest}, {self.distance}m, {self.line!r})"


class Graph:
    """
    Weighted directed graph stored as adjacency lists.

    Attributes:
        station_lines: Mapping of station name to the list of lines serving it.
    """

    def __init__(self):
        self._adjacency = {}
        self._edge_count = 0
        self.station_lines = {}

    @property
    def node_count(self) -> int:
        """Number of nodes (stations) in the graph."""
        return len(self._adjacency)

    @property
    def edge_count(self) -> int:
        """Number of directed edges in the graph."""
        return self._edge_count

    @property
    def adjacency_lists(self) -> dict:
        """Read access to the adjacency dictionary (node -> list of Edge)."""
        return self._adjacency

    def add_node(self, node) -> None:
        """Add a node if it does not exist yet."""
        self._adjacency.setdefault(int(node), [])

    def set_station_lines(self, station_name, lines) -> None:
        """Record the lines that serve a station (duplicates are removed, order kept)."""
        self.station_lines[station_name] = list(dict.fromkeys(str(line) for line in lines))

    def add_edge(self, edge: Edge) -> None:
        """Add a directed edge, creating its endpoint nodes if necessary."""
        if not isinstance(edge, Edge):
            raise TypeError("add_edge expects an Edge instance")
        self.add_node(edge.source)
        self.add_node(edge.dest)
        self._adjacency[edge.source].append(edge)
        self._edge_count += 1

    def adjacency(self, node) -> list:
        """Return the outgoing edges of a node (empty list if unknown)."""
        return self._adjacency.get(node, [])

    def nodes(self) -> list:
        """Return all node identifiers."""
        return list(self._adjacency)

    def edges(self):
        """Iterate over every directed edge in the graph."""
        for outgoing in self._adjacency.values():
            yield from outgoing

    def has_edge(self, source, dest) -> bool:
        """Return True if a directed edge source -> dest exists."""
        return any(edge.dest == dest for edge in self.adjacency(source))

    def update_edge_distance(self, source, dest, distance) -> int:
        """
        Update the distance of every edge source -> dest.

        Returns:
            The number of edges updated.
        """
        updated = 0
        for edge in self.adjacency(source):
            if edge.dest == dest:
                edge.distance = float(distance)
                updated += 1
        return updated

    def lines_of_station(self, station_name) -> list:
        """Return the lines serving a station by name."""
        return list(self.station_lines.get(station_name, []))
