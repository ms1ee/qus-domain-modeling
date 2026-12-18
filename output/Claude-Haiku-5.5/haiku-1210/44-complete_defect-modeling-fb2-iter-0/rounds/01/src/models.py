"""Core domain model classes: stations, lines, connections, the weighted graph,
and the route/transfer/segment result structures."""

from dataclasses import dataclass, field


@dataclass
class Station:
    """A subway station identified by its official name and internal number."""

    name: str
    number: str
    is_transfer_station: bool = False


@dataclass
class Line:
    """A subway line identified by its name and identifier."""

    name: str
    identifier: str


@dataclass
class Connection:
    """A direct connection (track section) between two adjacent stations."""

    source: str
    dest: str
    distance_meters: float
    line: str


class Edge:
    """A directed weighted edge of the subway graph.

    ``source`` and ``dest`` are station numbers. ``weight`` equals the
    distance in meters, and ``line`` is the subway line the edge belongs to.
    """

    __slots__ = ("source", "dest", "distance", "line")

    def __init__(self, source: str, dest: str, distance: float, line: str) -> None:
        self.source = source
        self.dest = dest
        self.distance = distance
        self.line = line

    @property
    def weight(self) -> float:
        """Edge weight (the actual distance in meters)."""
        return self.distance

    def __repr__(self) -> str:
        return f"Edge({self.source!r}->{self.dest!r}, {self.distance}m, {self.line!r})"


class Graph:
    """Weighted undirected graph of subway stations.

    Station numbers are normally assigned by the caller (see ``DataManager``).
    Nodes referenced by ``add_edge`` or ``set_station_lines`` that were not
    registered explicitly are created automatically, using the given value as
    their node key; in that case the station name and number are identical.
    """

    def __init__(self) -> None:
        self.adjacency_list: dict[str, list[Edge]] = {}
        self.station_to_number: dict[str, str] = {}
        self.number_to_station: dict[str, str] = {}
        self.station_lines: dict[str, list[str]] = {}

    def _ensure_node(self, station_number: str) -> None:
        """Create the adjacency entry of a node if it does not exist yet."""
        self.adjacency_list.setdefault(station_number, [])

    def register_station(self, station_name: str, station_number: str) -> None:
        """Register a station node under the given name and number."""
        if station_name in self.station_to_number:
            raise ValueError(f"station '{station_name}' is already registered")
        if station_number in self.number_to_station:
            raise ValueError(f"station number '{station_number}' is already in use")
        self.station_to_number[station_name] = station_number
        self.number_to_station[station_number] = station_name
        self._ensure_node(station_number)
        self.station_lines.setdefault(station_name, [])

    def set_station_lines(self, station_name: str, lines) -> None:
        """Set the list of line names serving a station (duplicates removed, order kept).

        The station is created if it is not yet known.
        """
        unique: list[str] = []
        for line in lines:
            if line not in unique:
                unique.append(line)
        self.station_lines[station_name] = unique
        if station_name not in self.station_to_number and station_name not in self.adjacency_list:
            self._ensure_node(station_name)

    def add_edge(self, edge: Edge) -> None:
        """Add an undirected edge: it is stored in both adjacency lists.

        Unknown endpoints are created automatically.
        """
        if edge.source == edge.dest:
            raise ValueError("self-loops are not allowed")
        if edge.distance < 0:
            raise ValueError("edge distance must be non-negative")
        self._ensure_node(edge.source)
        self._ensure_node(edge.dest)
        self.adjacency_list[edge.source].append(edge)
        self.adjacency_list[edge.dest].append(
            Edge(edge.dest, edge.source, edge.distance, edge.line)
        )

    def neighbors(self, station_number: str) -> list:
        """Return the outgoing edges of a station number (empty list if unknown)."""
        return self.adjacency_list.get(station_number, [])

    def has_station(self, station_name: str) -> bool:
        """Return True if a station name or node key is known to the graph."""
        return station_name in self.station_to_number or station_name in self.adjacency_list

    def number_of(self, station_name: str) -> str:
        """Return the station number of a station name.

        Falls back to the name itself when the station was never registered.
        Raises KeyError if the station is unknown.
        """
        if station_name in self.station_to_number:
            return self.station_to_number[station_name]
        if station_name in self.adjacency_list:
            return station_name
        raise KeyError(station_name)

    def name_of(self, station_number: str) -> str:
        """Return the station name of a station number.

        Falls back to the number itself when the node was never registered.
        """
        if station_number in self.number_to_station:
            return self.number_to_station[station_number]
        if station_number in self.adjacency_list:
            return station_number
        raise KeyError(station_number)

    def station_names(self) -> list[str]:
        """Return all station names sorted alphabetically."""
        names = set(self.station_to_number)
        names.update(self.station_lines)
        return sorted(names)

    def line_names(self) -> list[str]:
        """Return all line names present in the network, sorted."""
        lines = set()
        for names in self.station_lines.values():
            lines.update(names)
        for edges in self.adjacency_list.values():
            for edge in edges:
                lines.add(edge.line)
        return sorted(lines)

    def edge_count(self) -> int:
        """Return the number of undirected edges."""
        return sum(len(edges) for edges in self.adjacency_list.values()) // 2

    def __len__(self) -> int:
        return len(self.adjacency_list)


@dataclass
class Segment:
    """A contiguous run of stations travelled on one line."""

    line: str
    start_station: str
    end_station: str
    stations: list[str] = field(default_factory=list)


@dataclass
class Transfer:
    """A transfer (line change) at a station."""

    station_name: str
    line_names: list[str] = field(default_factory=list)


@dataclass
class Route:
    """The result of a path query."""

    station_sequence: list[str]
    total_distance_meters: float
    transfer_count: int
    estimated_time_minutes: float
    involved_lines: list[str]
    segments: list[Segment] = field(default_factory=list)
    transfers: list[Transfer] = field(default_factory=list)
