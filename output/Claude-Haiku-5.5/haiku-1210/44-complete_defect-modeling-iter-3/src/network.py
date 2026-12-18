"""Subway network management.

``SubwayNetwork`` owns the station registry (names <-> station numbers), the
weighted ``Graph``, data update operations, and data integrity checks.
"""

from collections import deque
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from data_loader import DATA_FILE_PATH, load_subway_data
from models import Edge, Graph, Station

MAIN_LINES = (
    "Line 1",
    "Line 2",
    "Line 4",
    "Line 5",
    "Line 6",
    "Line 8",
    "Line 10",
    "Line 13",
    "Line 14",
    "Line 15",
    "Changping Line",
    "Yizhuang Line",
    "Fangshan Line",
    "Airport Line",
)
MIN_STATIONS_PER_LINE = 2
MIN_SEGMENT_DISTANCE_M = 100
MAX_SEGMENT_DISTANCE_M = 10000
STATION_NUMBER_PREFIX = "S"


@dataclass
class IntegrityReport:
    """Result of a data integrity check."""

    errors: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        """True when no errors were found (warnings are allowed)."""
        return not self.errors


class SubwayNetwork:
    """Beijing Subway network: station registry, graph and data management.

    Attributes:
        name: Human-readable network name.
        data_source: Where the data came from (file path or description).
        graph: The weighted undirected station graph.
        load_warnings: Non-fatal issues found while loading the dataset.
    """

    def __init__(self, name: str = "Beijing Subway", data_source: str = DATA_FILE_PATH):
        self.name = name
        self.data_source = data_source
        self.graph = Graph()
        self.load_warnings: List[str] = []
        self._name_to_number: Dict[str, str] = {}
        self._number_to_name: Dict[str, str] = {}
        self._next_index = 1

    # ------------------------------------------------------------------
    # Construction
    # ------------------------------------------------------------------
    @classmethod
    def from_data(
        cls,
        data: Dict[str, Any],
        name: str = "Beijing Subway",
        data_source: str = "<memory>",
    ) -> "SubwayNetwork":
        """Build a network from a dataset dictionary."""
        network = cls(name=name, data_source=data_source)
        for station in data.get("stations", []):
            network._register_station(station["name"], station.get("lines", []))

        for conn in data.get("connections", []):
            source = conn["source"]
            dest = conn["dest"]
            distance = conn["distance"]
            line = conn["line"]
            for endpoint in (source, dest):
                if endpoint not in network._name_to_number:
                    network.load_warnings.append(
                        f"Connection on '{line}' references unknown station "
                        f"'{endpoint}'; it was registered automatically"
                    )
                elif line not in network.graph.station_lines[endpoint]:
                    network.load_warnings.append(
                        f"Station '{endpoint}' is not listed as serving '{line}' "
                        f"but has a connection on that line"
                    )
            network.add_connection(source, dest, distance, line)
        return network

    @classmethod
    def from_file(cls, path: str = DATA_FILE_PATH) -> "SubwayNetwork":
        """Build a network from the JSON dataset file."""
        data = load_subway_data(path)
        return cls.from_data(data, data_source=path)

    def to_data(self) -> Dict[str, Any]:
        """Export the network in the dataset file format."""
        stations = [
            {"name": name, "lines": list(lines)}
            for name, lines in self.graph.station_lines.items()
        ]
        connections = [
            {
                "source": self.name_of(edge.source),
                "dest": self.name_of(edge.dest),
                "distance": edge.distance,
                "line": edge.line,
            }
            for edge in self.graph.edges()
        ]
        return {"stations": stations, "connections": connections}

    # ------------------------------------------------------------------
    # Station registry
    # ------------------------------------------------------------------
    def _new_station_number(self) -> str:
        number = f"{STATION_NUMBER_PREFIX}{self._next_index:04d}"
        self._next_index += 1
        return number

    def _register_station(self, name: str, lines=()) -> str:
        """Ensure a station exists and merge in the given lines. Returns its number."""
        if not isinstance(name, str) or not name.strip():
            raise ValueError("Station name must be a non-empty string")
        number = self._name_to_number.get(name)
        if number is None:
            number = self._new_station_number()
            self._name_to_number[name] = number
            self._number_to_name[number] = name
            self.graph.add_node(number)
            self.graph.set_station_lines(name, [])
        current = self.graph.station_lines[name]
        for line in lines:
            if line not in current:
                current.append(line)
        return number

    def has_station(self, name: str) -> bool:
        """Return True if a station with this exact name exists."""
        return name in self._name_to_number

    def station_number(self, name: str) -> str:
        """Return the station number for a station name.

        Raises:
            KeyError: If the station is unknown.
        """
        try:
            return self._name_to_number[name]
        except KeyError:
            raise KeyError(f"Unknown station: {name!r}") from None

    def name_of(self, number: str) -> str:
        """Return the station name for a station number."""
        return self._number_to_name[number]

    def station_info(self, name: str) -> Station:
        """Return a ``Station`` description for a station name."""
        return Station(
            name=name,
            station_number=self.station_number(name),
            is_transfer=self.is_transfer_station(name),
        )

    def station_names(self) -> List[str]:
        """Return all station names sorted alphabetically."""
        return sorted(self._name_to_number.keys())

    def lines(self) -> List[str]:
        """Return all line names sorted alphabetically."""
        found = set()
        for lines in self.graph.station_lines.values():
            found.update(lines)
        return sorted(found)

    def stations_on_line(self, line: str) -> List[str]:
        """Return the names of stations served by a line."""
        return [name for name, lines in self.graph.station_lines.items() if line in lines]

    def is_transfer_station(self, name: str) -> bool:
        """Return True if the station is served by more than one line."""
        return len(self.graph.station_lines.get(name, [])) > 1

    def resolve_station(self, text: str) -> Optional[str]:
        """Standardize user input to an official station name.

        Matching order: exact name, name without a trailing '站', then a
        case-insensitive match of either form. Returns None if no match.
        """
        candidate = (text or "").strip()
        if not candidate:
            return None
        variants = [candidate]
        if candidate.endswith("站") and len(candidate) > 1:
            variants.append(candidate[:-1].strip())

        for variant in variants:
            if variant in self._name_to_number:
                return variant

        lowered = {name.lower(): name for name in self._name_to_number}
        for variant in variants:
            key = variant.lower()
            if key in lowered:
                return lowered[key]
        return None

    # ------------------------------------------------------------------
    # Connections and data updates
    # ------------------------------------------------------------------
    def add_connection(self, source: str, dest: str, distance: float, line: str) -> Edge:
        """Add a connection between two stations on a line."""
        if not line or not str(line).strip():
            raise ValueError("Connection line must be a non-empty string")
        a = self._register_station(source, [line])
        b = self._register_station(dest, [line])
        edge = Edge(a, b, distance, line)
        self.graph.add_edge(edge)
        return edge

    def add_line(self, line_name: str, station_names: List[str], distances: List[float]) -> None:
        """Add a new line as an ordered sequence of stations with segment distances.

        Args:
            line_name: Name of the new line; must not already exist.
            station_names: Ordered station names (at least two).
            distances: Distances in meters between consecutive stations.

        Raises:
            ValueError: On duplicate line name or inconsistent input.
        """
        if line_name in self.lines():
            raise ValueError(f"Line {line_name!r} already exists")
        if len(station_names) < 2:
            raise ValueError("A line needs at least two stations")
        if len(distances) != len(station_names) - 1:
            raise ValueError("Number of distances must be one less than number of stations")
        for index, distance in enumerate(distances):
            self.add_connection(station_names[index], station_names[index + 1], distance, line_name)

    def update_station(
        self,
        name: str,
        new_name: Optional[str] = None,
        lines: Optional[List[str]] = None,
    ) -> str:
        """Modify a station's name and/or lines. The station number is preserved.

        Returns:
            The (possibly new) station name.

        Raises:
            KeyError: If the station does not exist.
            ValueError: If the new name is already used by another station.
        """
        if name not in self._name_to_number:
            raise KeyError(f"Unknown station: {name!r}")
        target = new_name.strip() if new_name else name
        if target != name and target in self._name_to_number:
            raise ValueError(f"Station {target!r} already exists")

        number = self._name_to_number.pop(name)
        old_lines = self.graph.station_lines.pop(name)
        self._name_to_number[target] = number
        self._number_to_name[number] = target
        self.graph.station_lines[target] = list(lines) if lines is not None else old_lines
        return target

    def update_distance(
        self, a: str, b: str, distance: float, line: Optional[str] = None
    ) -> int:
        """Update the distance of the connection(s) between two stations.

        Returns:
            The number of connections updated.

        Raises:
            KeyError: If no matching connection exists.
            ValueError: If the distance is not positive.
        """
        if distance <= 0:
            raise ValueError("Distance must be positive")
        na = self.station_number(a)
        nb = self.station_number(b)
        edges = [e for e in self.graph.find_edges(na, nb) if line is None or e.line == line]
        if not edges:
            raise KeyError(f"No connection between {a!r} and {b!r}")
        for edge in edges:
            edge.distance = distance
        return len(edges)

    # ------------------------------------------------------------------
    # Data integrity
    # ------------------------------------------------------------------
    def check_integrity(self) -> IntegrityReport:
        """Run coverage, connection and distance checks on the network data."""
        report = IntegrityReport(warnings=list(self.load_warnings))

        # Station data coverage of main lines.
        for line in MAIN_LINES:
            count = len(self.stations_on_line(line))
            if count == 0:
                report.warnings.append(f"Coverage: main line '{line}' has no stations in the data")
            elif count < MIN_STATIONS_PER_LINE:
                report.warnings.append(
                    f"Coverage: main line '{line}' has only {count} station(s)"
                )

        # Station data consistency.
        for name, lines in self.graph.station_lines.items():
            if not lines:
                report.errors.append(f"Station data: '{name}' does not belong to any line")
        if len(set(self._number_to_name.keys())) != len(self._name_to_number):
            report.errors.append("Station data: station numbers are not unique")

        # Connection integrity and distance accuracy.
        seen = set()
        for edge in self.graph.edges():
            a = self.name_of(edge.source)
            b = self.name_of(edge.dest)
            if edge.source == edge.dest:
                report.errors.append(f"Connection: self-loop at '{a}' on '{edge.line}'")
                continue
            for endpoint in (a, b):
                if edge.line not in self.graph.station_lines.get(endpoint, []):
                    report.errors.append(
                        f"Connection: '{endpoint}' is not served by line '{edge.line}' "
                        f"({a} - {b})"
                    )
            if not isinstance(edge.distance, (int, float)) or edge.distance <= 0:
                report.errors.append(
                    f"Distance: non-positive distance {edge.distance!r} between '{a}' and '{b}'"
                )
            elif edge.distance < MIN_SEGMENT_DISTANCE_M:
                report.warnings.append(
                    f"Distance: suspiciously short segment {a} - {b} ({edge.distance} m)"
                )
            elif edge.distance > MAX_SEGMENT_DISTANCE_M:
                report.warnings.append(
                    f"Distance: suspiciously long segment {a} - {b} ({edge.distance} m)"
                )
            key = (frozenset((a, b)), edge.line)
            if key in seen:
                report.warnings.append(f"Connection: duplicate connection {a} - {b} ({edge.line})")
            seen.add(key)

        # Connectivity of the whole network.
        nodes = self.graph.nodes()
        if nodes:
            start = nodes[0]
            visited = {start}
            queue = deque([start])
            while queue:
                node = queue.popleft()
                for edge in self.graph.adjacent(node):
                    nxt = edge.other(node)
                    if nxt not in visited:
                        visited.add(nxt)
                        queue.append(nxt)
            unreachable = [self.name_of(n) for n in nodes if n not in visited]
            if unreachable:
                preview = ", ".join(unreachable[:10])
                report.errors.append(
                    f"Connectivity: {len(unreachable)} station(s) unreachable from "
                    f"'{self.name_of(start)}': {preview}"
                )
        return report
