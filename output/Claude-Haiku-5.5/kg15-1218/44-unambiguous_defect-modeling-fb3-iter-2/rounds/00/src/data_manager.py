"""Subway network data management: station mapping, graph construction,
integrity checks and data update operations."""

import unicodedata
from dataclasses import dataclass, field

from src.data_loader import DATA_FILE_PATH, DataLoadError, load_subway_data
from src.models import Edge, Graph, Line

# Main lines that must be represented in the network (PRD section 4.1).
REQUIRED_MAIN_LINES = (
    "Line 1", "Line 2", "Line 4", "Line 5", "Line 6", "Line 8", "Line 10",
    "Line 13", "Line 14", "Line 15", "Changping Line", "Yizhuang Line",
    "Fangshan Line", "Airport Line",
)

# Distances outside this range (meters) are reported as suspicious.
MIN_REASONABLE_DISTANCE_M = 100.0
MAX_REASONABLE_DISTANCE_M = 10000.0


@dataclass
class CheckResult:
    """Outcome of a data integrity check."""

    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @property
    def passed(self) -> bool:
        """True if no errors were found (warnings are allowed)."""
        return not self.errors

    def format(self) -> str:
        """Human-readable summary of the check."""
        lines = ["Data integrity check"]
        lines.append(f"Errors: {len(self.errors)}")
        for item in self.errors:
            lines.append(f"  [ERROR] {item}")
        lines.append(f"Warnings: {len(self.warnings)}")
        for item in self.warnings:
            lines.append(f"  [WARN] {item}")
        lines.append("Status: " + ("PASSED" if self.passed else "FAILED"))
        return "\n".join(lines)


class DataManager:
    """Owns the subway network: stations, lines, connections and the graph.

    Attributes:
        source_file: path of the dataset file.
        last_check_status: status of the most recent integrity check.
        station_to_number: mapping from official station name to graph number.
        number_to_name: reverse mapping from graph number to station name.
        station_lines: station name -> list of lines serving it.
        lines: line name -> Line.
        line_stations: line name -> station names on that line.
        connections: list of connection records (source, dest, distance, line).
        graph: the weighted undirected Graph used by path finding.
    """

    def __init__(self, source_file: str = DATA_FILE_PATH, data: dict | None = None):
        self.source_file = source_file
        self.data = data if data is not None else load_subway_data(source_file)
        self.last_check_status = "NOT_CHECKED"
        self.graph = Graph()
        self.station_to_number: dict[str, int] = {}
        self.number_to_name: dict[int, str] = {}
        self.station_lines: dict[str, list[str]] = {}
        self.lines: dict[str, Line] = {}
        self.line_stations: dict[str, list[str]] = {}
        self.connections: list[dict] = []
        self._name_index: dict[str, str] = {}
        self._next_number = 0
        self._build_from_data()

    # ------------------------------------------------------------------
    # Construction
    # ------------------------------------------------------------------
    def _build_from_data(self) -> None:
        """Populate all structures from the raw dataset."""
        try:
            for entry in self.data.get("stations", []):
                name = str(entry["name"]).strip()
                self._register_station(name, entry.get("lines", []))
            for conn in self.data.get("connections", []):
                source = str(conn["source"]).strip()
                dest = str(conn["dest"]).strip()
                line = str(conn["line"]).strip()
                distance = float(conn["distance"])
                self._register_station(source)
                self._register_station(dest)
                self._attach_line_to_station(source, line)
                self._attach_line_to_station(dest, line)
                self._add_connection_edge(source, dest, distance, line)
        except (KeyError, TypeError, ValueError) as exc:
            raise DataLoadError(f"Invalid subway dataset record: {exc}") from exc

    def _register_station(self, name: str, declared_lines=()) -> int:
        """Register a station (if new), assign its number and attach declared lines."""
        if name not in self.station_to_number:
            number = self._next_number
            self._next_number += 1
            self.station_to_number[name] = number
            self.number_to_name[number] = name
            self.station_lines[name] = []
            self._name_index[self._normalize_key(name)] = name
            self.graph.add_vertex(number)
            self.graph.set_station_lines(name, [])
        for line in declared_lines:
            self._attach_line_to_station(name, str(line).strip())
        return self.station_to_number[name]

    def _ensure_line(self, line: str) -> None:
        if line not in self.lines:
            self.lines[line] = Line(line, line in REQUIRED_MAIN_LINES)
            self.line_stations.setdefault(line, [])

    def _attach_line_to_station(self, name: str, line: str) -> None:
        """Associate a station with a line (idempotent)."""
        self._ensure_line(line)
        station_line_list = self.station_lines[name]
        if line not in station_line_list:
            station_line_list.append(line)
        self.graph.set_station_lines(name, station_line_list)
        members = self.line_stations[line]
        if name not in members:
            members.append(name)

    def _add_connection_edge(self, source: str, dest: str, distance: float, line: str) -> None:
        """Record a connection and add it to the graph."""
        self.connections.append({"source": source, "dest": dest, "distance": distance, "line": line})
        a = self.station_to_number[source]
        b = self.station_to_number[dest]
        if a != b:
            self.graph.add_edge(Edge(a, b, distance, line))

    @staticmethod
    def _normalize_key(name: str) -> str:
        """Normalization used for matching user input against official names."""
        text = unicodedata.normalize("NFKC", str(name)).strip()
        text = "".join(text.split()).lower()
        if len(text) > 1 and text.endswith("站"):
            text = text[:-1]
        return text

    # ------------------------------------------------------------------
    # Queries
    # ------------------------------------------------------------------
    def standardize_station_name(self, raw_name: str) -> str | None:
        """Map user input to the official station name, or None if unknown."""
        if raw_name is None:
            return None
        return self._name_index.get(self._normalize_key(raw_name))

    def station_exists(self, name: str) -> bool:
        """Return True if the name (after standardization) is a known station."""
        return self.standardize_station_name(name) is not None

    def get_station_number(self, name: str) -> int:
        """Return the graph number of an official or standardizable station name."""
        official = self.standardize_station_name(name)
        if official is None:
            raise KeyError(f"Station '{name}' does not exist")
        return self.station_to_number[official]

    def station_names(self) -> list[str]:
        """All official station names, sorted."""
        return sorted(self.station_to_number.keys())

    def all_line_names(self) -> list[str]:
        """All line names in the network."""
        return list(self.lines.keys())

    def lines_of_station(self, name: str) -> list[str]:
        """Lines serving the given official station name."""
        official = self.standardize_station_name(name)
        if official is None:
            raise KeyError(f"Station '{name}' does not exist")
        return list(self.station_lines[official])

    def transfer_stations(self) -> list[str]:
        """Names of stations served by two or more lines."""
        return [name for name, lines in self.station_lines.items() if len(lines) >= 2]

    # ------------------------------------------------------------------
    # Data updates
    # ------------------------------------------------------------------
    def add_line(self, line_name: str, station_names: list[str], distances_m: list[float],
                 is_main_line: bool = False) -> None:
        """Add a new line as an ordered chain of stations with distances in meters.

        Unknown station names are registered as new stations.
        """
        line_name = (line_name or "").strip()
        if not line_name:
            raise ValueError("Line name must not be empty")
        if line_name in self.lines:
            raise ValueError(f"Line '{line_name}' already exists")
        if len(station_names) < 2:
            raise ValueError("A line needs at least two stations")
        if len(distances_m) != len(station_names) - 1:
            raise ValueError("Number of distances must equal number of stations minus one")
        for distance in distances_m:
            if distance <= 0:
                raise ValueError("Distances must be positive")

        resolved: list[str] = []
        for raw in station_names:
            official = self.standardize_station_name(raw)
            if official is None:
                official = str(raw).strip()
                if not official:
                    raise ValueError("Station name must not be empty")
                self._register_station(official)
            resolved.append(official)

        self._ensure_line(line_name)
        self.lines[line_name] = Line(line_name, is_main_line or line_name in REQUIRED_MAIN_LINES)
        for name in resolved:
            self._attach_line_to_station(name, line_name)
        for i, distance in enumerate(distances_m):
            self._add_connection_edge(resolved[i], resolved[i + 1], float(distance), line_name)

    def update_station(self, name: str, new_name: str | None = None,
                       lines: list[str] | None = None) -> str:
        """Rename a station and/or replace its list of lines. Returns the resulting name."""
        old = self.standardize_station_name(name)
        if old is None:
            raise KeyError(f"Station '{name}' does not exist")

        if new_name is not None and new_name.strip() and new_name.strip() != old:
            new = new_name.strip()
            if self.standardize_station_name(new) is not None:
                raise ValueError(f"Station '{new}' already exists")
            number = self.station_to_number.pop(old)
            self.station_to_number[new] = number
            self.number_to_name[number] = new
            self.station_lines[new] = self.station_lines.pop(old)
            self._name_index.pop(self._normalize_key(old), None)
            self._name_index[self._normalize_key(new)] = new
            self.graph.station_lines.pop(old, None)
            for members in self.line_stations.values():
                for i, member in enumerate(members):
                    if member == old:
                        members[i] = new
            for record in self.connections:
                if record["source"] == old:
                    record["source"] = new
                if record["dest"] == old:
                    record["dest"] = new
            self.graph.set_station_lines(new, self.station_lines[new])
            old = new

        if lines is not None:
            unique: list[str] = []
            for line in lines:
                line = str(line).strip()
                if line and line not in unique:
                    unique.append(line)
            for line in unique:
                self._ensure_line(line)
            # Remove the station from lines it no longer serves.
            for line in list(self.station_lines[old]):
                if line not in unique and old in self.line_stations.get(line, []):
                    self.line_stations[line].remove(old)
            self.station_lines[old] = []
            for line in unique:
                self._attach_line_to_station(old, line)
            self.graph.set_station_lines(old, self.station_lines[old])
        return old

    def update_distance(self, name_a: str, name_b: str, distance_m: float,
                        line: str | None = None) -> None:
        """Update the distance (meters) of the connection between two adjacent stations."""
        a_name = self.standardize_station_name(name_a)
        b_name = self.standardize_station_name(name_b)
        if a_name is None or b_name is None:
            raise KeyError("Both stations must exist to update a distance")
        if distance_m <= 0:
            raise ValueError("Distance must be positive")

        a = self.station_to_number[a_name]
        b = self.station_to_number[b_name]
        matches = [
            e for e in self.graph.neighbors(a)
            if e.dest == b and (line is None or e.line == line)
        ]
        if not matches:
            raise ValueError(f"No direct connection between '{a_name}' and '{b_name}'")

        self.graph.remove_edges_between(a, b, line)
        for edge in matches:
            self.graph.add_edge(Edge(a, b, float(distance_m), edge.line))

        for record in self.connections:
            pair = {record["source"], record["dest"]}
            if pair == {a_name, b_name} and (line is None or record["line"] == line):
                record["distance"] = float(distance_m)

    # ------------------------------------------------------------------
    # Integrity checks
    # ------------------------------------------------------------------
    def check_integrity(self) -> CheckResult:
        """Run coverage, connection and distance checks and record the status."""
        result = CheckResult()

        # 1. Station data coverage of main lines.
        for line_name in REQUIRED_MAIN_LINES:
            members = self.line_stations.get(line_name, [])
            if not members:
                result.errors.append(f"Main line '{line_name}' is missing from the network")
            elif len(members) < 2:
                result.errors.append(
                    f"Main line '{line_name}' has only {len(members)} station(s)"
                )

        # 2. Connection relationships.
        declared: dict[str, set[str]] = {}
        for entry in self.data.get("stations", []):
            declared[str(entry.get("name", "")).strip()] = {
                str(x).strip() for x in entry.get("lines", [])
            }
        seen: set[tuple] = set()
        for record in self.connections:
            src, dst, line = record["source"], record["dest"], record["line"]
            if src == dst:
                result.errors.append(f"Connection on '{line}' links '{src}' to itself")
                continue
            if src not in self.station_to_number or dst not in self.station_to_number:
                result.errors.append(f"Connection references unknown station: {src} - {dst}")
            for end in (src, dst):
                if line not in declared.get(end, set()):
                    result.warnings.append(
                        f"Station '{end}' does not declare line '{line}' used by a connection"
                    )
            key = (min(src, dst), max(src, dst), line)
            if key in seen:
                result.warnings.append(f"Duplicate connection {src} - {dst} on '{line}'")
            seen.add(key)

        for name, number in self.station_to_number.items():
            if not self.graph.neighbors(number):
                result.warnings.append(f"Station '{name}' has no connections")
            if not self.station_lines.get(name):
                result.warnings.append(f"Station '{name}' has no line information")

        for line_name, members in self.line_stations.items():
            if len(members) < 2:
                continue
            adjacency: dict[str, set[str]] = {m: set() for m in members}
            for record in self.connections:
                if record["line"] == line_name and record["source"] in adjacency \
                        and record["dest"] in adjacency:
                    adjacency[record["source"]].add(record["dest"])
                    adjacency[record["dest"]].add(record["source"])
            start = members[0]
            visited = {start}
            stack = [start]
            while stack:
                current = stack.pop()
                for nxt in adjacency[current]:
                    if nxt not in visited:
                        visited.add(nxt)
                        stack.append(nxt)
            if len(visited) != len(members):
                result.warnings.append(f"Line '{line_name}' is not fully connected")

        # 3. Distance accuracy.
        for record in self.connections:
            distance = record["distance"]
            label = f"{record['source']} - {record['dest']} on '{record['line']}'"
            if distance <= 0:
                result.errors.append(f"Non-positive distance for {label}: {distance}")
            elif distance < MIN_REASONABLE_DISTANCE_M or distance > MAX_REASONABLE_DISTANCE_M:
                result.warnings.append(f"Unusual distance for {label}: {distance} m")

        self.last_check_status = "PASSED" if result.passed else "FAILED"
        return result
