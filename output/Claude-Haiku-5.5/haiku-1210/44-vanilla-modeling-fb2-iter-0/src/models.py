"""Graph and subway network data models.

Station numbers (integers) are the graph nodes. Station names are mapped to
numbers by ``SubwayNetwork``; ``Graph`` itself does not assign numbers.
"""

import math
import sys
from dataclasses import dataclass
from typing import Dict, Iterable, List, Optional, Tuple

BYTES_PER_MB = 1024 * 1024
_IGNORED_NAME_CHARS = set(" \t-_'.\u2019")


def normalize_station_name(name: str) -> str:
    """Return a lenient matching key for a station name.

    Case, whitespace, hyphens, underscores, apostrophes and periods are ignored.
    """
    return "".join(ch for ch in name.casefold() if ch not in _IGNORED_NAME_CHARS)


class Edge:
    """An undirected weighted connection between two stations on a given line.

    Attributes:
        source: Station number of one endpoint.
        dest: Station number of the other endpoint.
        distance: Distance in meters (also used as the edge weight).
        line: Name of the subway line the connection belongs to.
    """

    __slots__ = ("source", "dest", "distance", "line")

    def __init__(self, source: int, dest: int, distance: float, line: str) -> None:
        if source == dest:
            raise ValueError("an edge cannot connect a station to itself")
        if isinstance(distance, bool) or not isinstance(distance, (int, float)):
            raise TypeError("distance must be a number of meters")
        if math.isnan(distance) or distance < 0:
            raise ValueError("distance must be a non-negative number")
        self.source = source
        self.dest = dest
        self.distance = distance
        self.line = line

    @property
    def weight(self) -> float:
        """Edge weight used by shortest-path search (equal to the distance)."""
        return self.distance

    def other(self, node: int) -> int:
        """Return the endpoint opposite to ``node``."""
        if node == self.source:
            return self.dest
        if node == self.dest:
            return self.source
        raise ValueError(f"node {node} is not an endpoint of this edge")

    def __repr__(self) -> str:
        return f"Edge({self.source}, {self.dest}, {self.distance}, {self.line!r})"


class Graph:
    """Weighted undirected graph stored as adjacency lists.

    Also keeps ``station_lines``, mapping each station name to the lines serving it,
    which is used to recognise transfer stations.
    """

    def __init__(self) -> None:
        self._adj: Dict[int, List[Edge]] = {}
        self._edges: List[Edge] = []
        self.station_lines: Dict[str, List[str]] = {}

    def add_node(self, node: int) -> None:
        """Add a node if it does not already exist."""
        self._adj.setdefault(node, [])

    def has_node(self, node: int) -> bool:
        """Return True if ``node`` is part of the graph."""
        return node in self._adj

    def set_station_lines(self, station_name: str, lines: Iterable[str]) -> None:
        """Set the (deduplicated, order-preserving) lines serving a station."""
        unique: List[str] = []
        for line in lines:
            if line not in unique:
                unique.append(line)
        self.station_lines[station_name] = unique

    def add_edge(self, edge: Edge) -> None:
        """Add an undirected edge; it is registered in both endpoints' adjacency lists."""
        self.add_node(edge.source)
        self.add_node(edge.dest)
        self._adj[edge.source].append(edge)
        self._adj[edge.dest].append(edge)
        self._edges.append(edge)

    def adj(self, node: int) -> List[Edge]:
        """Return the list of edges incident to ``node``."""
        if node not in self._adj:
            raise KeyError(f"unknown node {node}")
        return self._adj[node]

    def nodes(self) -> List[int]:
        """Return all node numbers."""
        return list(self._adj.keys())

    def edges(self) -> List[Edge]:
        """Return all (unique) edges."""
        return list(self._edges)

    def find_edges(self, u: int, v: int) -> List[Edge]:
        """Return all edges directly connecting ``u`` and ``v``."""
        if u not in self._adj or v not in self._adj or u == v:
            return []
        return [edge for edge in self._adj[u] if edge.other(u) == v]

    def update_distance(self, u: int, v: int, distance: float) -> int:
        """Update the distance of all edges between ``u`` and ``v``.

        Returns:
            The number of edges updated.
        """
        if isinstance(distance, bool) or not isinstance(distance, (int, float)):
            raise TypeError("distance must be a number of meters")
        if math.isnan(distance) or distance < 0:
            raise ValueError("distance must be a non-negative number")
        matched = self.find_edges(u, v)
        for edge in matched:
            edge.distance = distance
        return len(matched)

    @property
    def node_count(self) -> int:
        """Number of nodes (stations)."""
        return len(self._adj)

    @property
    def edge_count(self) -> int:
        """Number of unique undirected edges (connections)."""
        return len(self._edges)

    def memory_usage_mb(self) -> float:
        """Approximate memory footprint of the graph structure in megabytes."""
        total = sys.getsizeof(self._adj) + sys.getsizeof(self._edges)
        for adjacency in self._adj.values():
            total += sys.getsizeof(adjacency)
        for edge in self._edges:
            total += sys.getsizeof(edge)
        return total / BYTES_PER_MB


@dataclass(frozen=True)
class Station:
    """Read-only view of a station.

    Attributes:
        station_id: String form of the station number.
        name: Official station name.
        is_transfer: True if the station is served by more than one line.
        lines: Lines serving the station.
    """

    station_id: str
    name: str
    is_transfer: bool
    lines: Tuple[str, ...] = ()


class SubwayNetwork:
    """The subway network: station name/number mapping plus the weighted graph."""

    def __init__(self) -> None:
        self.graph = Graph()
        self.station_to_number: Dict[str, int] = {}
        self.number_to_station: Dict[int, str] = {}
        self.load_warnings: List[str] = []
        self._normalized_index: Dict[str, str] = {}

    @classmethod
    def from_data(cls, data: dict) -> "SubwayNetwork":
        """Build a network from the parsed ``subway_data.json`` content.

        Invalid entries are skipped and recorded in ``load_warnings``.
        """
        if not isinstance(data, dict):
            raise ValueError("subway data must be a dict")
        network = cls()

        for entry in data.get("stations", []):
            try:
                name = entry["name"]
                lines = entry.get("lines", [])
            except (KeyError, TypeError, AttributeError):
                network.load_warnings.append(f"Invalid station entry skipped: {entry!r}")
                continue
            if not isinstance(name, str) or not name.strip():
                network.load_warnings.append(f"Station without a valid name skipped: {entry!r}")
                continue
            try:
                network.add_station(name.strip(), [str(line) for line in lines])
            except ValueError as exc:
                network.load_warnings.append(f"Station skipped ({exc}): {entry!r}")

        for entry in data.get("connections", []):
            try:
                src = entry["source"]
                dst = entry["dest"]
                distance = entry["distance"]
                line = entry["line"]
            except (KeyError, TypeError):
                network.load_warnings.append(f"Invalid connection entry skipped: {entry!r}")
                continue
            try:
                network.add_connection(str(src).strip(), str(dst).strip(), distance, str(line))
            except (KeyError, ValueError, TypeError) as exc:
                network.load_warnings.append(f"Connection skipped ({exc}): {entry!r}")
        return network

    def add_station(self, name: str, lines: Iterable[str] = ()) -> int:
        """Add a station (or merge lines into an existing one) and return its number."""
        name = name.strip()
        if not name:
            raise ValueError("station name cannot be empty")
        lines = [line for line in lines if line]
        if name in self.station_to_number:
            number = self.station_to_number[name]
            existing = list(self.graph.station_lines.get(name, []))
            for line in lines:
                if line not in existing:
                    existing.append(line)
            self.graph.set_station_lines(name, existing)
            return number

        number = len(self.station_to_number)
        self.station_to_number[name] = number
        self.number_to_station[number] = name
        self.graph.add_node(number)
        self.graph.set_station_lines(name, lines)
        self._normalized_index.setdefault(normalize_station_name(name), name)
        return number

    def add_connection(self, source_name: str, dest_name: str, distance: float, line: str) -> Edge:
        """Add a connection between two existing stations.

        Raises:
            KeyError: If either station does not exist.
            ValueError: If the connection data is invalid.
        """
        if not line:
            raise ValueError("connection line cannot be empty")
        src = self.station_number(source_name)
        dst = self.station_number(dest_name)
        edge = Edge(src, dst, distance, line)
        for number in (src, dst):
            station = self.number_to_station[number]
            lines = self.graph.station_lines[station]
            if line not in lines:
                lines.append(line)
        self.graph.add_edge(edge)
        return edge

    def station_number(self, name: str) -> int:
        """Return the number of the station called ``name``."""
        if name not in self.station_to_number:
            raise KeyError(f"unknown station '{name}'")
        return self.station_to_number[name]

    def station_name(self, number: int) -> str:
        """Return the name of the station with the given number."""
        if number not in self.number_to_station:
            raise KeyError(f"unknown station number {number}")
        return self.number_to_station[number]

    def has_station(self, name: str) -> bool:
        """Return True if a station with exactly this name exists."""
        return name in self.station_to_number

    def resolve_station_name(self, text: str) -> Optional[str]:
        """Map user input to the official station name, or None if it cannot be matched."""
        if text is None:
            return None
        stripped = text.strip()
        if not stripped:
            return None
        if stripped in self.station_to_number:
            return stripped
        return self._normalized_index.get(normalize_station_name(stripped))

    def get_station(self, name: str) -> Station:
        """Return a ``Station`` view for ``name``."""
        number = self.station_number(name)
        lines = tuple(self.graph.station_lines.get(name, []))
        return Station(station_id=str(number), name=name, is_transfer=len(lines) > 1, lines=lines)

    def station_names(self) -> List[str]:
        """Return all official station names, sorted."""
        return sorted(self.station_to_number)

    def lines(self) -> List[str]:
        """Return all line names present in the network, sorted."""
        found = set()
        for lines in self.graph.station_lines.values():
            found.update(lines)
        return sorted(found)

    def line_stations(self, line: str) -> List[str]:
        """Return the names of the stations served by ``line``, sorted."""
        return sorted(name for name, lines in self.graph.station_lines.items() if line in lines)

    def transfer_stations(self) -> List[str]:
        """Return the names of stations served by more than one line, sorted."""
        return sorted(name for name, lines in self.graph.station_lines.items() if len(lines) > 1)

    @property
    def node_count(self) -> int:
        """Number of stations."""
        return self.graph.node_count

    @property
    def edge_count(self) -> int:
        """Number of connections."""
        return self.graph.edge_count

    def memory_usage_mb(self) -> float:
        """Approximate memory usage of the network in megabytes."""
        return self.graph.memory_usage_mb()
