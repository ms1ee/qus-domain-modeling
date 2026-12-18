"""Graph data structures for the subway network.

Stations are identified by integer station numbers that are assigned by the
caller (see ``subway_network.SubwayNetwork``). Station names and the lines
serving each station are kept in ``Graph.station_lines``.
"""

from dataclasses import dataclass
from typing import Dict, List, Set, Tuple


@dataclass(frozen=True)
class Edge:
    """A weighted connection between two adjacent stations on one subway line.

    Attributes:
        source: station number of one endpoint.
        dest: station number of the other endpoint.
        distance: physical distance in meters (also used as the edge weight).
        line: name of the subway line that serves this connection.
    """

    source: int
    dest: int
    distance: float
    line: str

    @property
    def weight(self) -> float:
        """Edge weight used by the path algorithms (equal to the distance in meters)."""
        return self.distance


class Graph:
    """Weighted undirected graph stored as adjacency lists.

    Every call to :meth:`add_edge` registers the connection in both directions,
    so the adjacency list of each endpoint contains an outgoing edge.
    """

    def __init__(self) -> None:
        self._adjacency: Dict[int, List[Edge]] = {}
        self._edge_keys: Set[Tuple[int, int, str]] = set()
        # Mapping: station name -> list of line names serving the station.
        self.station_lines: Dict[str, List[str]] = {}

    # ----------------------------------------------------------- nodes
    def add_node(self, node: int) -> None:
        """Add a station node if it is not already present."""
        if node not in self._adjacency:
            self._adjacency[node] = []

    def has_node(self, node: int) -> bool:
        """Return True if the station number exists in the graph."""
        return node in self._adjacency

    def nodes(self) -> List[int]:
        """Return all station numbers in ascending order."""
        return sorted(self._adjacency)

    # ----------------------------------------------------------- edges
    def add_edge(self, edge: Edge) -> bool:
        """Add an undirected edge.

        Returns:
            True if the edge was added, False if an identical connection
            (same endpoints and same line) already existed.

        Raises:
            TypeError: if the edge is not an Edge or the distance is not numeric.
            ValueError: if the edge is a self-loop or its distance is not positive.
        """
        if not isinstance(edge, Edge):
            raise TypeError("add_edge expects an Edge instance")
        if isinstance(edge.distance, bool) or not isinstance(edge.distance, (int, float)):
            raise TypeError("Edge distance must be a number of meters")
        if not edge.distance > 0:
            raise ValueError("Edge distance must be a positive number of meters")
        if edge.source == edge.dest:
            raise ValueError("A station cannot be connected to itself")

        key = (min(edge.source, edge.dest), max(edge.source, edge.dest), edge.line)
        if key in self._edge_keys:
            return False
        self._edge_keys.add(key)

        self.add_node(edge.source)
        self.add_node(edge.dest)
        self._adjacency[edge.source].append(edge)
        self._adjacency[edge.dest].append(
            Edge(edge.dest, edge.source, edge.distance, edge.line)
        )
        return True

    def neighbors(self, node: int) -> List[Edge]:
        """Return the outgoing edges of a station (empty list for unknown stations)."""
        return self._adjacency.get(node, [])

    def edges(self) -> List[Edge]:
        """Return each undirected edge once, oriented from the lower to the higher station number."""
        result: List[Edge] = []
        for node in sorted(self._adjacency):
            for edge in self._adjacency[node]:
                if edge.source < edge.dest:
                    result.append(edge)
        return result

    # ----------------------------------------------------------- station data
    def set_station_lines(self, station_name: str, lines: List[str]) -> None:
        """Set the line names serving a station, removing duplicates while keeping order."""
        unique: List[str] = []
        for line in lines:
            if line not in unique:
                unique.append(line)
        self.station_lines[station_name] = unique

    def get_station_lines(self, station_name: str) -> List[str]:
        """Return a copy of the line names serving a station."""
        return list(self.station_lines.get(station_name, []))

    # ----------------------------------------------------------- statistics
    @property
    def node_count(self) -> int:
        """Number of stations in the graph."""
        return len(self._adjacency)

    @property
    def edge_count(self) -> int:
        """Number of undirected connections in the graph."""
        return len(self._edge_keys)
