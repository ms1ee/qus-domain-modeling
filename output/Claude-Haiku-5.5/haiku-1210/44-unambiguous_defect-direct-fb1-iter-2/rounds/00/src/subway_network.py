"""Subway network management: builds the graph from the dataset and supports updates.

The ``SubwayNetwork`` class owns the station-number mapping (``station_to_number``),
the graph itself, and the line registry. Station numbers are assigned here, not
by ``Graph``.
"""

from typing import Dict, Iterable, List, Optional, Sequence, Tuple

from data_loader import load_subway_data
from models import Edge, Graph


class NetworkError(ValueError):
    """Raised when a network query or update is invalid."""


def _clean(value) -> str:
    """Convert a raw value to a stripped string ('' for None)."""
    if value is None:
        return ""
    return str(value).strip()


def _normalize_key(name: str) -> str:
    """Return a lookup key: whitespace removed, case folded, trailing '站' removed."""
    key = "".join(name.split()).casefold()
    if key.endswith("站"):
        key = key[:-1]
    return key


class SubwayNetwork:
    """Weighted undirected model of the Beijing Subway network.

    Attributes:
        station_to_number: Mapping from official station name to station number.
        number_to_station: Mapping from station number to station name.
        lines: Mapping from line name to the names of stations it serves.
        graph: The ``Graph`` holding adjacency lists and station-line info.
    """

    def __init__(self, data: Optional[dict] = None) -> None:
        if data is None:
            data = load_subway_data()
        self.station_to_number: Dict[str, int] = {}
        self.number_to_station: Dict[int, str] = {}
        self.lines: Dict[str, List[str]] = {}
        self.graph = Graph()
        self._edge_index: Dict[Tuple[int, int], Edge] = {}
        self._norm_index: Dict[str, str] = {}
        self._build(data)

    # ----- construction ---------------------------------------------------
    def _build(self, data: dict) -> None:
        """Populate stations, lines and edges from the raw dataset."""
        for entry in data.get("stations", []):
            if not isinstance(entry, dict):
                continue
            name = _clean(entry.get("name"))
            if not name:
                continue
            self._register_station(name)
            for line in entry.get("lines") or []:
                line_name = _clean(line)
                if line_name:
                    self._attach_line(name, line_name)

        for conn in data.get("connections", []):
            if not isinstance(conn, dict):
                continue
            source = _clean(conn.get("source"))
            dest = _clean(conn.get("dest"))
            line = _clean(conn.get("line"))
            try:
                distance = int(conn.get("distance"))
            except (TypeError, ValueError):
                continue
            if not source or not dest or not line or source == dest or distance <= 0:
                continue
            a = self._register_station(source)
            b = self._register_station(dest)
            self._attach_line(source, line)
            self._attach_line(dest, line)
            self._add_connection(a, b, distance, line)

    def _register_station(self, name: str) -> int:
        """Return the number of a station, creating it if needed."""
        if name in self.station_to_number:
            return self.station_to_number[name]
        number = len(self.station_to_number)
        self.station_to_number[name] = number
        self.number_to_station[number] = name
        self._norm_index.setdefault(_normalize_key(name), name)
        self.graph.add_vertex(number)
        self.graph.set_station_lines(name, [])
        return number

    def _attach_line(self, name: str, line: str) -> None:
        """Record that a station is served by a line."""
        station_lines = self.graph.station_lines.setdefault(name, [])
        if line not in station_lines:
            station_lines.append(line)
        stations = self.lines.setdefault(line, [])
        if name not in stations:
            stations.append(name)

    def _add_connection(self, a: int, b: int, distance: int, line: str) -> bool:
        """Add an edge between two station numbers unless the pair already exists."""
        key = (min(a, b), max(a, b))
        if key in self._edge_index:
            return False
        edge = Edge(a, b, distance, line)
        self.graph.add_edge(edge)
        self._edge_index[key] = edge
        return True

    # ----- lookup ---------------------------------------------------------
    def find_station(self, raw_name: str) -> Optional[str]:
        """Return the official station name for user input, or None if unknown."""
        text = _clean(raw_name)
        if not text:
            return None
        if text in self.station_to_number:
            return text
        return self._norm_index.get(_normalize_key(text))

    def resolve_station(self, raw_name: str) -> str:
        """Return the official station name or raise NetworkError."""
        name = self.find_station(raw_name)
        if name is None:
            raise NetworkError(f"station '{_clean(raw_name)}' does not exist")
        return name

    def get_station_number(self, name: str) -> int:
        """Return the number of a station given its (official) name."""
        return self.station_to_number[self.resolve_station(name)]

    def station_name(self, number: int) -> str:
        """Return the name of a station given its number."""
        return self.number_to_station[number]

    def stations(self) -> List[str]:
        """Return all station names."""
        return list(self.station_to_number.keys())

    def line_names(self) -> List[str]:
        """Return all line names."""
        return list(self.lines.keys())

    def line_exists(self, line: str) -> bool:
        """Return True if a line with this name exists."""
        return line in self.lines

    def lines_of_station(self, name: str) -> List[str]:
        """Return the lines serving a station."""
        return self.graph.get_station_lines(name)

    def transfer_stations(self) -> List[str]:
        """Return the names of stations served by more than one line."""
        return [name for name in self.stations() if len(self.lines_of_station(name)) > 1]

    def get_edge(self, a: str, b: str) -> Optional[Edge]:
        """Return the edge joining two stations by name, or None."""
        na = self.get_station_number(a)
        nb = self.get_station_number(b)
        return self._edge_index.get((min(na, nb), max(na, nb)))

    # ----- data management ------------------------------------------------
    def add_station(self, name: str, lines: Iterable[str] = ()) -> int:
        """Add a new station with its lines and return its number."""
        clean = _clean(name)
        if not clean:
            raise NetworkError("station name must not be empty")
        if clean in self.station_to_number:
            raise NetworkError(f"station '{clean}' already exists")
        number = self._register_station(clean)
        for line in lines:
            line_name = _clean(line)
            if line_name:
                self._attach_line(clean, line_name)
        return number

    def update_station_lines(self, name: str, lines: Iterable[str]) -> None:
        """Replace the set of lines serving an existing station."""
        canonical = self.resolve_station(name)
        for line in self.lines_of_station(canonical):
            stations = self.lines.get(line, [])
            if canonical in stations:
                stations.remove(canonical)
        new_lines = [_clean(line) for line in lines if _clean(line)]
        self.graph.set_station_lines(canonical, [])
        for line in new_lines:
            self._attach_line(canonical, line)

    def update_distance(self, a: str, b: str, distance: int) -> None:
        """Update the distance in meters of the connection between two stations."""
        if isinstance(distance, bool) or not isinstance(distance, (int, float)) or distance <= 0:
            raise NetworkError("distance must be a positive number of meters")
        edge = self.get_edge(a, b)
        if edge is None:
            raise NetworkError(f"no direct connection between '{a}' and '{b}'")
        edge.distance = int(distance)

    def add_line(self, line_name: str, station_names: Sequence[str], distances: Sequence[int]) -> None:
        """Add a new line as an ordered sequence of stations with inter-station distances.

        Args:
            line_name: Name of the new line.
            station_names: Ordered station names along the line (at least two).
            distances: Distance in meters between consecutive stations
                (``len(station_names) - 1`` values).

        Raises:
            NetworkError: If the line already exists or the data is invalid.
        """
        line = _clean(line_name)
        if not line:
            raise NetworkError("line name must not be empty")
        if line in self.lines:
            raise NetworkError(f"line '{line}' already exists")
        names = [_clean(name) for name in station_names]
        if len(names) < 2:
            raise NetworkError("a line needs at least two stations")
        if len(distances) != len(names) - 1:
            raise NetworkError("expected one distance per pair of consecutive stations")
        for distance in distances:
            if isinstance(distance, bool) or not isinstance(distance, (int, float)) or distance <= 0:
                raise NetworkError("distances must be positive numbers of meters")
        for a, b in zip(names, names[1:]):
            if a == b:
                raise NetworkError("consecutive stations must differ")
            if a in self.station_to_number and b in self.station_to_number:
                key = (
                    min(self.station_to_number[a], self.station_to_number[b]),
                    max(self.station_to_number[a], self.station_to_number[b]),
                )
                if key in self._edge_index:
                    raise NetworkError(f"connection between '{a}' and '{b}' already exists")

        for name in names:
            self._register_station(name)
        for a, b, distance in zip(names, names[1:], distances):
            self._attach_line(a, line)
            self._attach_line(b, line)
            self._add_connection(
                self.station_to_number[a], self.station_to_number[b], int(distance), line
            )
        self.lines.setdefault(line, [])
        for name in names:
            if name not in self.lines[line]:
                self.lines[line].append(name)


def build_network(data: Optional[dict] = None) -> SubwayNetwork:
    """Convenience constructor returning a ``SubwayNetwork`` for the given or default data."""
    return SubwayNetwork(data)
