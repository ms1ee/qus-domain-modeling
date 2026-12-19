"""Core domain models: weighted subway graph, edges, and routes.

Station numbers (integers) are the graph nodes. Each station name maps to
exactly one node, so transfers are represented by a change of line between
two consecutive edges that meet at the same station.

A connection added with :meth:`Graph.add_edge` is usable in both directions
(the graph is a weighted undirected graph stored as adjacency lists). Each
direction is stored as its own :class:`Edge`, so a connection listed in both
directions is stored only once per direction.
"""

from dataclasses import dataclass, field
from typing import Dict, Iterator, List, Set, Tuple


class Edge:
    """A weighted connection between two station nodes.

    Attributes:
        source: Station number where the traversal starts.
        dest: Station number where the traversal ends.
        distance: Actual distance in meters.
        line: Name of the subway line operating this connection.
    """

    __slots__ = ("source", "dest", "distance", "line")

    def __init__(self, source: int, dest: int, distance: float, line: str) -> None:
        self.source = source
        self.dest = dest
        self.distance = float(distance)
        self.line = line

    @property
    def weight(self) -> float:
        """Edge weight used by path search (equal to the distance in meters)."""
        return self.distance

    def __repr__(self) -> str:
        return f"Edge({self.source}->{self.dest}, {self.distance}m, {self.line!r})"


class Graph:
    """Weighted graph of subway stations stored as adjacency lists.

    Station numbers are assigned by the caller. Adding a connection stores
    traversable edges in both directions.
    """

    def __init__(self) -> None:
        self._adjacency: Dict[int, List[Edge]] = {}
        self._edge_keys: Set[Tuple[int, int, str]] = set()
        self._edge_count = 0
        self.station_lines: Dict[str, List[str]] = {}
        self.station_to_number: Dict[str, int] = {}
        self.number_to_station: Dict[int, str] = {}

    @property
    def node_count(self) -> int:
        """Number of station nodes (registered or referenced by edges)."""
        return len(set(self._adjacency) | set(self.number_to_station))

    @property
    def edge_count(self) -> int:
        """Number of stored directed edges."""
        return self._edge_count

    def register_station(self, station_name: str, number: int) -> None:
        """Associate a station name with a node number."""
        self.station_to_number[station_name] = number
        self.number_to_station[number] = station_name
        self._adjacency.setdefault(number, [])

    def set_station_lines(self, station_name: str, lines: List[str]) -> None:
        """Store the list of subway lines serving a station."""
        self.station_lines[station_name] = list(lines)

    def lines_of(self, station_name: str) -> List[str]:
        """Return the lines serving a station (copy of the stored list)."""
        return list(self.station_lines.get(station_name, []))

    def is_transfer_station(self, station_name: str) -> bool:
        """True if the station is served by more than one line."""
        return len(self.station_lines.get(station_name, [])) > 1

    def add_edge(self, edge: Edge) -> None:
        """Add a connection usable in both directions.

        The forward edge (source -> dest) and the reverse edge (dest -> source)
        are stored. A direction already present for the same line is not
        stored twice.
        """
        self._adjacency.setdefault(edge.source, [])
        self._adjacency.setdefault(edge.dest, [])
        for start, end in ((edge.source, edge.dest), (edge.dest, edge.source)):
            key = (start, end, edge.line)
            if key in self._edge_keys:
                continue
            self._edge_keys.add(key)
            self._adjacency[start].append(Edge(start, end, edge.distance, edge.line))
            self._edge_count += 1

    def edges_from(self, number: int) -> List[Edge]:
        """Return the outgoing edges of a station node."""
        return self._adjacency.get(number, [])

    def all_edges(self) -> Iterator[Edge]:
        """Iterate over every stored edge."""
        for edges in self._adjacency.values():
            yield from edges

    def name_of(self, number: int) -> str:
        """Return the station name for a node number (or its number as text)."""
        return self.number_to_station.get(number, str(number))


@dataclass
class Route:
    """A computed journey.

    Attributes:
        station_sequence: Station names in the order produced by the path search,
            i.e. from the ending station back to the starting station.
        edges: Edges aligned with the sequence (``edges[i]`` ends at
            ``station_sequence[i]``).
        total_distance_meters: Sum of the edge distances.
        transfer_count: Number of line changes along the route.
        fare: Fare in yuan.
        estimated_time_minutes: Estimated travel time.
        involved_lines: Distinct line names used, in order of first use.
        transfers: Tuples of (station name, line before transfer, line after transfer),
            in travel order.
    """

    station_sequence: List[str]
    edges: List[Edge]
    total_distance_meters: float
    transfer_count: int
    fare: int
    estimated_time_minutes: float
    involved_lines: List[str]
    transfers: List[Tuple[str, str, str]] = field(default_factory=list)
