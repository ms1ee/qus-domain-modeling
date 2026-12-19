"""
Core data models: stations, weighted edges and the graph container.

The subway network is modelled as a weighted UNDIRECTED graph: a connection
between two stations can be travelled in both directions with the same
distance. The graph stores every connection in both adjacency lists, so path
algorithms can simply iterate ``adjacency(node)``. Each physical connection is
counted once in ``edge_count`` and ``edges()``; duplicate connections (same
station pair on the same line, in either order) are ignored.

Station numbers are assigned by the caller (see ``network.py``), not by the graph.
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
    A connection between two station numbers.

    Attributes:
        source: Station number of one endpoint.
        dest: Station number of the other endpoint.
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
    Weighted undirected graph stored as adjacency lists.

    Attributes:
        station_lines: Mapping of station name to the list of lines serving it.
    """

    def __init__(self):
        self._adjacency = {}
        self._logical_edges = []
        self._edge_keys = set()
        self.station_lines = {}

    @property
    def node_count(self) -> int:
        """Number of nodes (stations) in the graph."""
        return len(self._adjacency)

    @property
    def edge_count(self) -> int:
        """Number of distinct connections in the graph."""
        return len(self._logical_edges)

    @property
    def adjacency_lists(self) -> dict:
        """Read access to the adjacency dictionary (node -> list of Edge)."""
        return self._adjacency

    def add_node(self, node) -> None:
        """Add a node if it does not exist yet."""
        self._adjacency.setdefault(int(node), [])

    def set_station_lines(self, station_name, lines) -> None:
        """Record the lines that serve a station (duplicates removed, order kept)."""
        self.station_lines[station_name] = list(dict.fromkeys(str(line) for line in lines))

    def add_edge(self, edge: Edge) -> None:
        """
        Add an undirected connection.

        The edge is stored in the adjacency lists of both endpoints. Adding the
        same station pair on the same line again has no effect.
        """
        if not isinstance(edge, Edge):
            raise TypeError("add_edge expects an Edge instance")
        key = (frozenset((edge.source, edge.dest)), edge.line)
        if key in self._edge_keys:
            return
        self._edge_keys.add(key)

        self.add_node(edge.source)
        self.add_node(edge.dest)
        self._adjacency[edge.source].append(edge)
        if edge.dest != edge.source:
            self._adjacency[edge.dest].append(Edge(edge.dest, edge.source, edge.distance, edge.line))
        self._logical_edges.append(edge)

    def adjacency(self, node) -> list:
        """Return the edges incident to a node, usable in either direction."""
        return self._adjacency.get(node, [])

    def nodes(self) -> list:
        """Return all node identifiers."""
        return list(self._adjacency)

    def edges(self):
        """Iterate over every distinct connection once."""
        yield from self._logical_edges

    def has_edge(self, source, dest) -> bool:
        """Return True if the two stations are directly connected."""
        return any(edge.dest == dest for edge in self.adjacency(source))

    def update_edge_distance(self, source, dest, distance) -> int:
        """
        Update the distance of the connection between two stations (all lines).

        Returns:
            The number of connections updated.
        """
        updated = 0
        for edge in self._logical_edges:
            if {edge.source, edge.dest} == {source, dest}:
                edge.distance = float(distance)
                updated += 1
        for node in (source, dest):
            for edge in self.adjacency(node):
                if {edge.source, edge.dest} == {source, dest}:
                    edge.distance = float(distance)
        return updated

    def lines_of_station(self, station_name) -> list:
        """Return the lines serving a station by name."""
        return list(self.station_lines.get(station_name, []))
