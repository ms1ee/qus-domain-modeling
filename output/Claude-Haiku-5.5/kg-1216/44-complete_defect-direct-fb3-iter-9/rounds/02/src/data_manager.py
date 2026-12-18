"""Data management: integrity checks and update operations on the subway dataset."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field

from data_loader import DATA_FILE_PATH, load_subway_data, save_subway_data
from network import SubwayNetwork

REQUIRED_LINES: list[str] = [
    "Line 1", "Line 2", "Line 4", "Line 5", "Line 6", "Line 8", "Line 10",
    "Line 13", "Line 14", "Line 15", "Changping Line", "Yizhuang Line",
    "Fangshan Line", "Airport Line",
]
MIN_SEGMENT_DISTANCE_M = 100
MAX_SEGMENT_DISTANCE_M = 10000


@dataclass
class IntegrityReport:
    """Result of a data integrity check, grouped by category."""

    coverage_issues: list[str] = field(default_factory=list)
    connection_issues: list[str] = field(default_factory=list)
    distance_issues: list[str] = field(default_factory=list)

    @property
    def is_ok(self) -> bool:
        """True if no issues were found in any category."""
        return not (self.coverage_issues or self.connection_issues or self.distance_issues)

    def as_lines(self) -> list[str]:
        """Render the report as human-readable lines."""
        if self.is_ok:
            return ["Data integrity check passed: no issues found."]
        lines: list[str] = []
        sections = (
            ("Coverage", self.coverage_issues),
            ("Connections", self.connection_issues),
            ("Distances", self.distance_issues),
        )
        for title, issues in sections:
            lines.append(f"[{title}] {len(issues)} issue(s)")
            if issues:
                lines.extend(f"  - {issue}" for issue in issues)
            else:
                lines.append("  OK")
        return lines


def _count_components(nodes: set[str], adjacency: dict[str, set[str]]) -> int:
    """Count connected components with breadth-first search."""
    seen: set[str] = set()
    components = 0
    for start in nodes:
        if start in seen:
            continue
        components += 1
        queue = deque([start])
        seen.add(start)
        while queue:
            current = queue.popleft()
            for neighbour in adjacency.get(current, ()):
                if neighbour not in seen:
                    seen.add(neighbour)
                    queue.append(neighbour)
    return components


def check_coverage(data: dict, required_lines: list[str]) -> list[str]:
    """Verify that stations exist and that the required main lines are covered."""
    issues: list[str] = []
    stations = data.get("stations", [])
    if not stations:
        issues.append("Dataset contains no stations")

    all_lines: set[str] = set()
    for station in stations:
        lines = station.get("lines", [])
        if not lines:
            issues.append(f"Station '{station['name']}' has no line information")
        all_lines.update(lines)
    for conn in data.get("connections", []):
        all_lines.add(conn["line"])

    for line in required_lines:
        if line not in all_lines:
            issues.append(f"Required line '{line}' is not covered by any station")
    return issues


def check_connections(data: dict) -> list[str]:
    """Verify connection relationships: endpoints, lines, duplicates and connectivity."""
    issues: list[str] = []
    station_lines: dict[str, list[str]] = {
        st["name"]: list(st.get("lines", [])) for st in data.get("stations", [])
    }
    seen: set[tuple] = set()
    adjacency: dict[str, set[str]] = {}

    for idx, conn in enumerate(data.get("connections", [])):
        a, b, line = conn["source"], conn["dest"], conn["line"]
        label = f"connection #{idx + 1} ({a} - {b}, {line})"

        if a not in station_lines:
            issues.append(f"{label}: source station is not defined in stations")
        if b not in station_lines:
            issues.append(f"{label}: destination station is not defined in stations")
        if a == b:
            issues.append(f"{label}: connects a station to itself")

        for end in (a, b):
            served = station_lines.get(end)
            if served and line not in served:
                issues.append(f"{label}: line '{line}' is not served by station '{end}'")

        key = (frozenset((a, b)), line)
        if key in seen:
            issues.append(f"{label}: duplicate connection")
        seen.add(key)

        adjacency.setdefault(a, set()).add(b)
        adjacency.setdefault(b, set()).add(a)

    if station_lines:
        for name in station_lines:
            if name not in adjacency:
                issues.append(f"Station '{name}' has no connections")
        nodes = set(station_lines) | set(adjacency)
        components = _count_components(nodes, adjacency)
        if components > 1:
            issues.append(f"Network is split into {components} disconnected components")
    return issues


def check_distances(data: dict) -> list[str]:
    """Verify that every segment distance is a plausible positive number."""
    issues: list[str] = []
    for idx, conn in enumerate(data.get("connections", [])):
        distance = conn["distance"]
        label = f"connection #{idx + 1} ({conn['source']} - {conn['dest']})"
        if isinstance(distance, bool) or not isinstance(distance, (int, float)):
            issues.append(f"{label}: distance is not numeric")
        elif distance <= 0:
            issues.append(f"{label}: distance must be positive, got {distance}")
        elif distance < MIN_SEGMENT_DISTANCE_M or distance > MAX_SEGMENT_DISTANCE_M:
            issues.append(
                f"{label}: distance {distance} m is outside the plausible range "
                f"[{MIN_SEGMENT_DISTANCE_M}, {MAX_SEGMENT_DISTANCE_M}] m"
            )
    return issues


class DataManager:
    """Manages the raw subway dataset: integrity checks and updates.

    Attributes:
        data: the raw dataset dictionary (stations and connections).
        path: file path the dataset was loaded from (used by save()).
    """

    def __init__(self, data: dict, path: str | None = None) -> None:
        self.data = data
        self.path = path

    @classmethod
    def from_file(cls, path: str = DATA_FILE_PATH) -> "DataManager":
        """Create a manager by loading the dataset from a JSON file."""
        return cls(load_subway_data(path), path)

    def build_network(self) -> SubwayNetwork:
        """Build a fresh SubwayNetwork graph from the current dataset."""
        return SubwayNetwork(self.data)

    def line_names(self) -> list[str]:
        """Return the sorted names of all lines in the dataset."""
        lines: set[str] = set()
        for st in self.data.get("stations", []):
            lines.update(st.get("lines", []))
        for conn in self.data.get("connections", []):
            lines.add(conn["line"])
        return sorted(lines)

    # ----- integrity ---------------------------------------------------------
    def check_integrity(self, required_lines: list[str] | None = None) -> IntegrityReport:
        """Run coverage, connection and distance checks on the dataset."""
        required = REQUIRED_LINES if required_lines is None else required_lines
        return IntegrityReport(
            coverage_issues=check_coverage(self.data, required),
            connection_issues=check_connections(self.data),
            distance_issues=check_distances(self.data),
        )

    # ----- helpers -----------------------------------------------------------
    def _find_station_entry(self, name: str, required: bool = True) -> dict | None:
        for entry in self.data.get("stations", []):
            if entry["name"] == name:
                return entry
        if required:
            raise KeyError(f"station '{name}' does not exist")
        return None

    # ----- updates -----------------------------------------------------------
    def add_line(self, line_name: str, station_names: list[str], distances: list[int]) -> None:
        """Add a new line with an ordered station sequence and segment distances.

        Args:
            line_name: name of the new line (must be unique).
            station_names: ordered station names along the line (at least 2).
            distances: distance in meters between consecutive stations
                (len(station_names) - 1 values).

        Raises:
            ValueError: on invalid or conflicting input.
        """
        line_name = line_name.strip()
        if not line_name:
            raise ValueError("line name must not be empty")
        if line_name in self.line_names():
            raise ValueError(f"line '{line_name}' already exists")
        if len(station_names) < 2:
            raise ValueError("a line needs at least two stations")
        if len(set(station_names)) != len(station_names):
            raise ValueError("station sequence must not contain duplicates")
        if len(distances) != len(station_names) - 1:
            raise ValueError("distances must contain one value per consecutive station pair")
        for d in distances:
            if isinstance(d, bool) or not isinstance(d, (int, float)) or d <= 0:
                raise ValueError(f"invalid distance {d!r}: must be a positive number")

        for name in station_names:
            entry = self._find_station_entry(name, required=False)
            if entry is None:
                self.data.setdefault("stations", []).append(
                    {"name": name, "lines": [line_name]}
                )
            elif line_name not in entry.setdefault("lines", []):
                entry["lines"].append(line_name)

        connections = self.data.setdefault("connections", [])
        for i, d in enumerate(distances):
            connections.append({
                "source": station_names[i],
                "dest": station_names[i + 1],
                "distance": d,
                "line": line_name,
            })

    def modify_station(
        self,
        old_name: str,
        new_name: str | None = None,
        add_lines: list[str] | None = None,
        remove_lines: list[str] | None = None,
    ) -> None:
        """Rename a station and/or change the lines serving it.

        Raises:
            KeyError: if the station does not exist.
            ValueError: if the new name is empty or already used.
        """
        entry = self._find_station_entry(old_name)

        if new_name is not None and new_name != old_name:
            new_name = new_name.strip()
            if not new_name:
                raise ValueError("new station name must not be empty")
            if self._find_station_entry(new_name, required=False) is not None:
                raise ValueError(f"station '{new_name}' already exists")
            entry["name"] = new_name
            for conn in self.data.get("connections", []):
                if conn["source"] == old_name:
                    conn["source"] = new_name
                if conn["dest"] == old_name:
                    conn["dest"] = new_name

        lines = entry.setdefault("lines", [])
        for line in add_lines or []:
            if line not in lines:
                lines.append(line)
        for line in remove_lines or []:
            if line in lines:
                lines.remove(line)

    def update_distance(
        self, source: str, dest: str, distance: int, line: str | None = None
    ) -> int:
        """Update the distance of connections between two stations.

        Returns:
            The number of connections updated.

        Raises:
            ValueError: if the distance is not a positive number.
            KeyError: if no matching connection exists.
        """
        if isinstance(distance, bool) or not isinstance(distance, (int, float)) or distance <= 0:
            raise ValueError("distance must be a positive number")
        count = 0
        for conn in self.data.get("connections", []):
            same_pair = {conn["source"], conn["dest"]} == {source, dest}
            if same_pair and (line is None or conn["line"] == line):
                conn["distance"] = distance
                count += 1
        if count == 0:
            raise KeyError(f"no connection between '{source}' and '{dest}'")
        return count

    def save(self, path: str | None = None) -> None:
        """Persist the dataset to `path` (or the path it was loaded from)."""
        target = path or self.path
        if not target:
            raise ValueError("no output path specified for saving the dataset")
        save_subway_data(self.data, target)
