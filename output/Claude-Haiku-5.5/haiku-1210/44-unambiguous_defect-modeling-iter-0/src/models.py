"""Core graph data structures for the Beijing Subway network.

The network is a weighted undirected graph. Stations are identified by
station numbers (assigned by the caller, e.g. ``data_loader.build_graph``),
while station names are kept as human-readable labels.
"""

from typing import Dict, List


class Edge:
    """A weighted, undirected connection between two adjacent stations.

    Attributes:
        source: Station number of one endpoint.
        dest: Station number of the other endpoint.
        distance: Physical distance between the stations in meters.
        line: Name of the subway line operating this connection.
    """

    __slots__ = ("source", "dest", "distance", "line")

    def __init__(self, source: str, dest: str, distance: float, line: str) -> None:
        if source == dest:
            raise ValueError("An edge cannot connect a station to itself")
        if isinstance(distance, bool) or not isinstance(distance, (int, float)):
            raise TypeError("Edge distance must be a number of meters")
        if distance < 0:
            raise ValueError("Edge distance must be non-negative")
        self.source = source
        self.dest = dest
        self.distance = distance
        self.line = line

    @property
    def weight(self) -> float:
        """Edge weight used by shortest-path algorithms (distance in meters)."""
        return self.distance

    def other(self, node: str) -> str:
        """Return the endpoint of this edge that is not ``node``."""
        if node == self.source:
            return self.dest
        if node == self.dest:
            return self.source
        raise ValueError(f"Station {node} is not an endpoint of this edge")

    def __repr__(self) -> str:
        return (f"Edge({self.source!r}, {self.dest!r}, "
                f"distance={self.distance}, line={self.line!r})")


class Graph:
    """Weighted undirected graph of subway stations.

    The graph keeps:
        adjacency_list: station number -> list of incident Edge objects.
        station_lines: station name -> list of line names serving the station.
        station_to_number: station name -> station number.
        number_to_station: station number -> station name.

    Station numbers are supplied by the caller through ``register_station``.
    A station served by more than one line is a transfer (interchange) station.
    """

    def __init__(self) -> None:
        self.adjacency_list: Dict[str, List[Edge]] = {}
        self.station_lines: Dict[str, List[str]] = {}
        self.station_to_number: Dict[str, str] = {}
        self.number_to_station: Dict[str, str] = {}
        self._edge_count = 0

    # ------------------------------------------------------------------
    # Size information
    # ------------------------------------------------------------------
    @property
    def node_count(self) -> int:
        """Number of stations (nodes) in the graph."""
        return len(self.number_to_station)

    @property
    def edge_count(self) -> int:
        """Number of connections (edges) in the graph."""
        return self._edge_count

    # ------------------------------------------------------------------
    # Station management
    # ------------------------------------------------------------------
    def has_station(self, name: str) -> bool:
        """Return True when a station with this name exists."""
        return name in self.station_to_number

    def has_number(self, number: str) -> bool:
        """Return True when a station with this number exists."""
        return number in self.number_to_station

    def register_station(self, name: str, number: str) -> None:
        """Register a new station with a caller-assigned number."""
        if name in self.station_to_number:
            raise ValueError(f"Station '{name}' is already registered")
        if number in self.number_to_station:
            raise ValueError(f"Station number '{number}' is already in use")
        self.station_to_number[name] = number
        self.number_to_station[number] = name
        self.adjacency_list[number] = []
        self.station_lines[name] = []

    def number_of(self, name: str) -> str:
        """Return the station number for a station name."""
        try:
            return self.station_to_number[name]
        except KeyError as exc:
            raise KeyError(f"Unknown station: '{name}'") from exc

    def name_of(self, number: str) -> str:
        """Return the station name for a station number."""
        try:
            return self.number_to_station[number]
        except KeyError as exc:
            raise KeyError(f"Unknown station number: '{number}'") from exc

    def set_station_lines(self, name: str, lines: List[str]) -> None:
        """Replace the list of lines serving a station (duplicates removed)."""
        if not self.has_station(name):
            raise KeyError(f"Unknown station: '{name}'")
        unique: List[str] = []
        for line in lines:
            if line and line not in unique:
                unique.append(line)
        self.station_lines[name] = unique

    def add_station_line(self, name: str, line: str) -> None:
        """Record that a station is served by ``line`` (no-op if already known)."""
        if not self.has_station(name):
            raise KeyError(f"Unknown station: '{name}'")
        if line and line not in self.station_lines[name]:
            self.station_lines[name].append(line)

    def lines_of(self, name: str) -> List[str]:
        """Return a copy of the lines serving a station."""
        return list(self.station_lines.get(name, []))

    def is_transfer_station(self, name: str) -> bool:
        """Return True when more than one line serves the station."""
        return len(self.station_lines.get(name, [])) > 1

    def station_names(self) -> List[str]:
        """Return all station names sorted alphabetically."""
        return sorted(self.station_to_number)

    def all_lines(self) -> List[str]:
        """Return every line name present in the network, sorted."""
        lines = set()
        for station_line_list in self.station_lines.values():
            lines.update(station_line_list)
        for edges in self.adjacency_list.values():
            for edge in edges:
                lines.add(edge.line)
        return sorted(lines)

    # ------------------------------------------------------------------
    # Edge management
    # ------------------------------------------------------------------
    def add_edge(self, edge: Edge) -> None:
        """Add an undirected edge between two registered stations."""
        for node in (edge.source, edge.dest):
            if node not in self.adjacency_list:
                raise KeyError(f"Edge endpoint {node} is not a registered station")
        self.adjacency_list[edge.source].append(edge)
        self.adjacency_list[edge.dest].append(edge)
        self._edge_count += 1

    def get_edges(self, number: str) -> List[Edge]:
        """Return the edges incident to a station number."""
        return self.adjacency_list.get(number, [])
