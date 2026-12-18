"""Core data structures: Station, Edge, Graph, TransferInfo and Path."""

from dataclasses import dataclass, field
from typing import Dict, Iterable, List


@dataclass
class Station:
    """A station identified by an integer id and a string station number."""

    station_id: int
    station_number: str
    name: str


class Edge:
    """A weighted, undirected connection between two stations.

    Attributes:
        source: station number of one endpoint.
        dest: station number of the other endpoint.
        distance: physical distance in meters (also exposed as ``weight``).
        line: name of the subway line operating this connection.
    """

    __slots__ = ("source", "dest", "distance", "line")

    def __init__(self, source: int, dest: int, distance: float, line: str) -> None:
        if source == dest:
            raise ValueError("Edge endpoints must be different stations")
        if distance < 0:
            raise ValueError("Edge distance must be non-negative")
        self.source = source
        self.dest = dest
        self.distance = float(distance)
        self.line = line

    @property
    def weight(self) -> float:
        """Edge weight used by shortest-path search (equal to the distance in meters)."""
        return self.distance

    def other(self, node: int) -> int:
        """Return the endpoint opposite to ``node``."""
        if node == self.source:
            return self.dest
        if node == self.dest:
            return self.source
        raise ValueError(f"Node {node} is not an endpoint of this edge")

    def __repr__(self) -> str:
        return (f"Edge({self.source}, {self.dest}, "
                f"distance={self.distance}, line={self.line!r})")


class Graph:
    """Weighted undirected graph whose nodes are station numbers.

    Station numbers are assigned by the caller (see network.SubwayNetwork).
    The graph also keeps the line affiliation of every station name.

    Attributes:
        adjacency: dict mapping station number -> list of incident Edge objects.
        station_lines: dict mapping station name -> list of line names.
    """

    def __init__(self) -> None:
        self.adjacency: Dict[int, List[Edge]] = {}
        self.station_lines: Dict[str, List[str]] = {}
        self._edges: List[Edge] = []

    @property
    def node_count(self) -> int:
        """Number of nodes (stations) in the graph."""
        return len(self.adjacency)

    @property
    def edge_count(self) -> int:
        """Number of undirected edges in the graph."""
        return len(self._edges)

    def add_node(self, node: int) -> None:
        """Add a node with no edges if it does not already exist."""
        self.adjacency.setdefault(node, [])

    def has_node(self, node: int) -> bool:
        """Return True if the node exists in the graph."""
        return node in self.adjacency

    def set_station_lines(self, station_name: str, lines: Iterable[str]) -> None:
        """Set the line affiliation of a station (duplicates removed, order kept)."""
        self.station_lines[station_name] = list(dict.fromkeys(lines))

    def add_edge(self, edge: Edge) -> None:
        """Add an undirected edge, registering it in both endpoints' adjacency lists."""
        self.add_node(edge.source)
        self.add_node(edge.dest)
        self.adjacency[edge.source].append(edge)
        self.adjacency[edge.dest].append(edge)
        self._edges.append(edge)

    def neighbors(self, node: int) -> List[Edge]:
        """Return the list of edges incident to ``node``."""
        return self.adjacency.get(node, [])

    def edges_between(self, a: int, b: int) -> List[Edge]:
        """Return all edges joining nodes ``a`` and ``b``."""
        return [e for e in self.adjacency.get(a, []) if e.other(a) == b]

    def all_edges(self) -> List[Edge]:
        """Return a copy of the list of all edges."""
        return list(self._edges)

    def nodes(self) -> List[int]:
        """Return the list of all node numbers."""
        return list(self.adjacency.keys())


@dataclass
class TransferInfo:
    """A transfer point: the station and the lines involved in the change."""

    station_name: str
    line_names: List[str] = field(default_factory=list)


@dataclass
class Path:
    """A computed route through the network.

    Attributes:
        stations: ordered station names from start to end.
        edges: ordered edges traversed (len(stations) - 1 items).
        total_distance_m: total travelled distance in meters.
        transfer_count: number of line changes along the route.
        involved_lines: unique line names used, in order of first use.
        transfers: details of every transfer station.
    """

    stations: List[str]
    edges: List[Edge]
    total_distance_m: float
    transfer_count: int
    involved_lines: List[str]
    transfers: List[TransferInfo] = field(default_factory=list)
