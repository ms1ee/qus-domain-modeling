"""Management of the Beijing Subway network data: loading, integrity checks and updates."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

from data_loader import DATA_FILE_PATH, load_subway_data
from errors import DataError, StationNotFoundError
from models import Edge, Graph

# Main lines that must be represented in the network (PRD section 4.1).
EXPECTED_MAIN_LINES: tuple[str, ...] = (
    "Line 1", "Line 2", "Line 4", "Line 5", "Line 6", "Line 8", "Line 10",
    "Line 13", "Line 14", "Line 15", "Changping Line", "Yizhuang Line",
    "Fangshan Line", "Airport Line",
)

# One representative station per main line used for coverage checks.
REPRESENTATIVE_STATIONS: dict[str, str] = {
    "Line 1": "Pingguoyuan",
    "Line 2": "Dongzhimen",
    "Line 4": "Xizhimen",
    "Line 5": "Songjiazhuang",
}

# Plausible range for inter-station distances in meters (accuracy check).
MIN_PLAUSIBLE_DISTANCE_M = 100
MAX_PLAUSIBLE_DISTANCE_M = 8000


@dataclass
class IntegrityReport:
    """Result of a data integrity check.

    Attributes:
        errors: Problems that make the data unreliable.
        warnings: Suspicious or incomplete data that does not block queries.
    """

    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        """True when no errors were found."""
        return not self.errors


def _validate_distance(distance: object) -> int:
    """Validate a distance in meters and return it as a positive integer."""
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise DataError(f"Distance must be a number of meters, got {distance!r}")
    if distance <= 0:
        raise DataError(f"Distance must be positive, got {distance!r}")
    return int(distance)


class SubwayNetwork:
    """In-memory model of the Beijing Subway network.

    Station numbers are assigned here (in data order, starting from 0) and used as the
    vertex identifiers of the underlying ``Graph``.

    Attributes:
        graph: The weighted undirected graph of stations.
        station_to_number: Official station name -> station number.
        number_to_station: Station number -> official station name.
        line_stations: Line name -> ordered list of station names served by that line.
        connections: Connection records (source, dest, distance, line) using station names.
        build_issues: Problems encountered while loading the raw data.
    """

    def __init__(self, data: Optional[dict] = None) -> None:
        self.graph = Graph()
        self.station_to_number: dict[str, int] = {}
        self.number_to_station: dict[int, str] = {}
        self.line_stations: dict[str, list[str]] = {}
        self.connections: list[dict] = []
        self.build_issues: list[str] = []
        self._next_number = 0
        if data is None:
            data = load_subway_data(DATA_FILE_PATH)
        self._build(data)

    @classmethod
    def from_file(cls, path: str = DATA_FILE_PATH) -> "SubwayNetwork":
        """Create a network from a JSON data file."""
        return cls(load_subway_data(path))

    # ------------------------------------------------------------ construction
    def _build(self, data: dict) -> None:
        """Populate the network from the raw dataset dictionary."""
        for station in data.get("stations", []):
            try:
                name = station["name"]
                lines = station.get("lines", [])
                self.add_station(name, lines)
            except (KeyError, TypeError, AttributeError, ValueError, DataError) as exc:
                self.build_issues.append(f"Skipped station {station!r}: {exc}")

        self._rebuild_line_index()

        for connection in data.get("connections", []):
            try:
                self.add_connection(
                    connection["source"],
                    connection["dest"],
                    connection["distance"],
                    connection["line"],
                )
            except (KeyError, TypeError, ValueError, DataError) as exc:
                self.build_issues.append(f"Skipped connection {connection!r}: {exc}")

        self._rebuild_line_index()

    def _rebuild_line_index(self) -> None:
        """Recompute the line -> stations index from the station-to-line data."""
        self.line_stations = {}
        for number in sorted(self.number_to_station):
            name = self.number_to_station[number]
            for line in self.graph.station_lines.get(name, []):
                self.line_stations.setdefault(line, []).append(name)

    # ----------------------------------------------------------------- lookups
    def find_station(self, name: object) -> Optional[str]:
        """Standardize a user-supplied station name to the official name.

        Whitespace is normalised and matching is case-insensitive.

        Returns:
            The official station name, or None if no unique match exists.
        """
        if not isinstance(name, str):
            return None
        cleaned = " ".join(name.split())
        if cleaned in self.station_to_number:
            return cleaned
        lowered = cleaned.casefold()
        matches = [official for official in self.station_to_number if official.casefold() == lowered]
        return matches[0] if len(matches) == 1 else None

    def get_number(self, name: str) -> int:
        """Return the station number for an official station name."""
        if name not in self.station_to_number:
            raise StationNotFoundError(f"Unknown station '{name}'")
        return self.station_to_number[name]

    def get_name(self, number: int) -> str:
        """Return the official station name for a station number."""
        return self.number_to_station[number]

    def station_names(self) -> list[str]:
        """Return all official station names in numbering order."""
        return [self.number_to_station[n] for n in sorted(self.number_to_station)]

    def lines(self) -> list[str]:
        """Return all line names in the network."""
        return list(self.line_stations.keys())

    @property
    def num_stations(self) -> int:
        """Number of stations in the network."""
        return len(self.station_to_number)

    @property
    def num_connections(self) -> int:
        """Number of connection records in the network."""
        return len(self.connections)

    def _require_number(self, name: str) -> int:
        """Return the station number for ``name`` or raise StationNotFoundError."""
        if not isinstance(name, str) or name not in self.station_to_number:
            raise StationNotFoundError(f"Station '{name}' does not exist in the network")
        return self.station_to_number[name]

    def _find_edges(self, u: int, v: int, line: Optional[str] = None) -> list[Edge]:
        """Return the distinct edges between stations ``u`` and ``v`` (optionally on ``line``)."""
        result: list[Edge] = []
        seen: set[int] = set()
        for edge in self.graph.adj(u):
            if edge.other(u) == v and (line is None or edge.line == line) and id(edge) not in seen:
                seen.add(id(edge))
                result.append(edge)
        return result

    # ------------------------------------------------------------ data updates
    def add_station(self, name: str, lines: list[str] | tuple[str, ...] = ()) -> int:
        """Add a new station and return its assigned station number."""
        if not isinstance(name, str) or not name.strip():
            raise DataError("Station name must be a non-empty string")
        name = " ".join(name.split())
        if name in self.station_to_number:
            raise DataError(f"Station '{name}' already exists")
        for line in lines:
            if not isinstance(line, str) or not line.strip():
                raise DataError("Line names must be non-empty strings")

        number = self._next_number
        self._next_number += 1
        self.station_to_number[name] = number
        self.number_to_station[number] = name
        self.graph.add_vertex(number)
        self.graph.set_station_lines(name, [line.strip() for line in lines])
        return number

    def add_connection(self, source: str, dest: str, distance: object, line: str) -> Edge:
        """Add a direct connection between two existing stations.

        Returns:
            The Edge that was inserted into the graph.
        """
        u = self._require_number(source)
        v = self._require_number(dest)
        if u == v:
            raise DataError("A station cannot be connected to itself")
        if not isinstance(line, str) or not line.strip():
            raise DataError("Connection line must be a non-empty string")
        meters = _validate_distance(distance)

        edge = Edge(u, v, meters, line)
        self.graph.add_edge(edge)
        self.connections.append(
            {
                "source": self.number_to_station[u],
                "dest": self.number_to_station[v],
                "distance": meters,
                "line": line,
            }
        )
        return edge

    def add_line(self, line_name: str, station_names: list[str], distances: list[int]) -> None:
        """Add a new subway line defined by an ordered station sequence and segment distances.

        Stations that do not yet exist are created; existing stations gain the new line.

        Args:
            line_name: Name of the new line.
            station_names: Ordered station names along the line.
            distances: Distances in meters between consecutive stations (len = stations - 1).

        Raises:
            DataError: If the line already exists or the input is invalid.
        """
        if not isinstance(line_name, str) or not line_name.strip():
            raise DataError("Line name must be a non-empty string")
        line_name = line_name.strip()
        if line_name in self.line_stations:
            raise DataError(f"Line '{line_name}' already exists")

        names = [" ".join(str(n).split()) for n in station_names]
        if len(names) < 2:
            raise DataError("A line needs at least two stations")
        if len(set(names)) != len(names):
            raise DataError("A line cannot list the same station twice")
        if len(distances) != len(names) - 1:
            raise DataError("Number of distances must equal the number of stations minus one")
        validated = [_validate_distance(d) for d in distances]

        for name in names:
            if name in self.station_to_number:
                number = self.station_to_number[name]
                current = list(self.graph.station_lines.get(name, []))
                self.graph.set_station_lines(name, current + [line_name])
            else:
                self.add_station(name, [line_name])

        for index in range(len(names) - 1):
            self.add_connection(names[index], names[index + 1], validated[index], line_name)

        self._rebuild_line_index()

    def modify_station(
        self,
        old_name: str,
        new_name: Optional[str] = None,
        lines: Optional[list[str]] = None,
    ) -> str:
        """Rename a station and/or replace the lines serving it.

        Returns:
            The official name of the station after modification.
        """
        if old_name not in self.station_to_number:
            raise StationNotFoundError(f"Station '{old_name}' does not exist in the network")

        number = self.station_to_number[old_name]
        target = old_name

        if new_name is not None and " ".join(new_name.split()) != old_name:
            new = " ".join(new_name.split())
            if not new:
                raise DataError("New station name must not be empty")
            if new in self.station_to_number:
                raise DataError(f"Station '{new}' already exists")
            self.station_to_number[new] = self.station_to_number.pop(old_name)
            self.number_to_station[number] = new
            self.graph.station_lines[new] = self.graph.station_lines.pop(old_name, [])
            for connection in self.connections:
                if connection["source"] == old_name:
                    connection["source"] = new
                if connection["dest"] == old_name:
                    connection["dest"] = new
            target = new

        if lines is not None:
            if not lines:
                raise DataError("A station must be served by at least one line")
            for line in lines:
                if not isinstance(line, str) or not line.strip():
                    raise DataError("Line names must be non-empty strings")
            self.graph.set_station_lines(target, [line.strip() for line in lines])

        self._rebuild_line_index()
        return target

    def update_distance(
        self,
        station_a: str,
        station_b: str,
        distance: object,
        line: Optional[str] = None,
    ) -> int:
        """Update the distance of the connection(s) between two adjacent stations.

        Returns:
            The number of edges updated.
        """
        u = self._require_number(station_a)
        v = self._require_number(station_b)
        meters = _validate_distance(distance)
        edges = self._find_edges(u, v, line)
        if not edges:
            raise DataError(
                f"No connection between '{station_a}' and '{station_b}'"
                + (f" on '{line}'" if line else "")
            )

        for edge in edges:
            edge.distance = meters

        name_a = self.number_to_station[u]
        name_b = self.number_to_station[v]
        for connection in self.connections:
            pair = {connection["source"], connection["dest"]}
            if pair == {name_a, name_b} and (line is None or connection["line"] == line):
                connection["distance"] = meters
        return len(edges)

    # --------------------------------------------------------- integrity check
    def check_integrity(self) -> IntegrityReport:
        """Run coverage, connection and distance accuracy checks on the network."""
        report = IntegrityReport()
        report.errors.extend(self.build_issues)

        # Coverage checks.
        if not self.station_to_number:
            report.errors.append("No stations are loaded")
        for line in EXPECTED_MAIN_LINES:
            if line not in self.line_stations:
                report.warnings.append(f"Main line '{line}' has no stations in the network")
        for line, station in REPRESENTATIVE_STATIONS.items():
            if station not in self.station_to_number:
                report.warnings.append(f"Representative station '{station}' of {line} is missing")

        # Station line data.
        for name in self.station_names():
            if not self.graph.station_lines.get(name):
                report.errors.append(f"Station '{name}' has no line information")

        # Connection integrity and distance accuracy.
        seen_pairs: set[tuple[frozenset, str]] = set()
        for connection in self.connections:
            source = connection["source"]
            dest = connection["dest"]
            distance = connection["distance"]
            line = connection["line"]
            label = f"'{source}' - '{dest}' ({line})"

            if source not in self.station_to_number or dest not in self.station_to_number:
                report.errors.append(f"Connection {label} references an unknown station")
                continue
            if source == dest:
                report.errors.append(f"Connection {label} links a station to itself")
            if isinstance(distance, bool) or not isinstance(distance, int) or distance <= 0:
                report.errors.append(f"Connection {label} has invalid distance {distance!r}")
            elif not (MIN_PLAUSIBLE_DISTANCE_M <= distance <= MAX_PLAUSIBLE_DISTANCE_M):
                report.warnings.append(
                    f"Connection {label} distance {distance} m is outside the plausible range"
                )
            for name in (source, dest):
                if line not in self.graph.station_lines.get(name, []):
                    report.errors.append(f"Station '{name}' is not listed as serving '{line}'")

            key = (frozenset((source, dest)), line)
            if key in seen_pairs:
                report.warnings.append(f"Duplicate connection {label}")
            seen_pairs.add(key)

        if self.graph.num_edges != len(self.connections):
            report.errors.append(
                f"Graph has {self.graph.num_edges} edges but {len(self.connections)} connection records exist"
            )

        # Connectivity checks.
        for name in self.station_names():
            if not self.graph.adj(self.station_to_number[name]):
                report.warnings.append(f"Station '{name}' has no connections")

        visited: set[int] = set()
        components = 0
        for number in sorted(self.number_to_station):
            if number in visited:
                continue
            components += 1
            stack = [number]
            visited.add(number)
            while stack:
                current = stack.pop()
                for edge in self.graph.adj(current):
                    neighbour = edge.other(current)
                    if neighbour not in visited:
                        visited.add(neighbour)
                        stack.append(neighbour)
        if components > 1:
            report.warnings.append(f"Network is split into {components} disconnected groups")

        return report
