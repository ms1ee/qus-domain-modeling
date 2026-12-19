"""Data management: integrity checks and data update operations."""

import copy
from collections import deque
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence

from data_loader import DATA_FILE_PATH, save_subway_data, validate_subway_data
from models import SubwayNetwork

# Main lines that must be covered by the dataset.
MAIN_LINES: List[str] = [
    "Line 1", "Line 2", "Line 4", "Line 5", "Line 6", "Line 8", "Line 10",
    "Line 13", "Line 14", "Line 15", "Changping Line", "Yizhuang Line",
    "Fangshan Line", "Airport Line",
]
MIN_STATIONS_PER_MAIN_LINE = 2
MIN_REASONABLE_DISTANCE_M = 100
MAX_REASONABLE_DISTANCE_M = 10000


@dataclass
class IntegrityReport:
    """Result of a data integrity check."""

    errors: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)

    @property
    def is_ok(self) -> bool:
        """True when no errors were found (warnings are allowed)."""
        return not self.errors

    def format(self) -> str:
        """Render the report as human-readable text."""
        lines = ["Data integrity check:"]
        if not self.errors and not self.warnings:
            lines.append("  All checks passed.")
        for message in self.errors:
            lines.append(f"  [ERROR] {message}")
        for message in self.warnings:
            lines.append(f"  [WARNING] {message}")
        lines.append("Result: PASSED" if self.is_ok else "Result: FAILED")
        return "\n".join(lines)


class DataManager:
    """Manages the subway dataset: checks, updates and persistence.

    All modifications work on an internal deep copy; call ``save`` to persist.
    """

    def __init__(self, data: dict) -> None:
        validate_subway_data(data)
        self._data = copy.deepcopy(data)

    @property
    def data(self) -> dict:
        """The managed dataset dictionary."""
        return self._data

    def build_network(self) -> SubwayNetwork:
        """Build a SubwayNetwork model from the current data."""
        return SubwayNetwork.from_data(self._data)

    # ------------------------------------------------------------------ checks
    def check_integrity(self) -> IntegrityReport:
        """Run coverage, connection and distance checks."""
        report = IntegrityReport()
        stations: Dict[str, List[str]] = {}
        for entry in self._data["stations"]:
            name = entry["name"]
            if name in stations:
                report.errors.append(f"Duplicate station entry '{name}'")
            if not entry["lines"]:
                report.errors.append(f"Station '{name}' does not belong to any line")
            stations[name] = list(entry["lines"])

        connections = self._data["connections"]

        # Coverage of main lines.
        connected_lines = {conn["line"] for conn in connections}
        for line in MAIN_LINES:
            count = sum(1 for lines in stations.values() if line in lines)
            if count < MIN_STATIONS_PER_MAIN_LINE:
                report.errors.append(
                    f"Main line '{line}' has only {count} station(s); coverage incomplete"
                )
            if line not in connected_lines:
                report.errors.append(f"Main line '{line}' has no connection data")

        # Connection integrity and distance accuracy.
        adjacency: Dict[str, set] = {name: set() for name in stations}
        seen_pairs = set()
        for index, conn in enumerate(connections):
            src, dst, line = conn["source"], conn["dest"], conn["line"]
            distance = conn["distance"]
            label = f"connection #{index} ({src} - {dst}, {line})"
            if src not in stations or dst not in stations:
                report.errors.append(f"{label}: references an unknown station")
                continue
            if src == dst:
                report.errors.append(f"{label}: station connects to itself")
                continue
            for end in (src, dst):
                if line not in stations[end]:
                    report.errors.append(f"{label}: station '{end}' is not on line '{line}'")
            if isinstance(distance, bool) or not isinstance(distance, (int, float)) or distance <= 0:
                report.errors.append(f"{label}: distance must be a positive number")
                continue
            if distance < MIN_REASONABLE_DISTANCE_M or distance > MAX_REASONABLE_DISTANCE_M:
                report.warnings.append(
                    f"{label}: distance {distance} m is outside the reasonable range "
                    f"[{MIN_REASONABLE_DISTANCE_M}, {MAX_REASONABLE_DISTANCE_M}] m"
                )
            key = (line, frozenset((src, dst)))
            if key in seen_pairs:
                report.warnings.append(f"{label}: duplicate connection")
            seen_pairs.add(key)
            adjacency[src].add(dst)
            adjacency[dst].add(src)

        for name in stations:
            if not adjacency[name]:
                report.warnings.append(f"Station '{name}' has no connections")

        # Connectivity of the whole network.
        if stations:
            start = next(iter(stations))
            visited = {start}
            queue = deque([start])
            while queue:
                current = queue.popleft()
                for neighbour in adjacency[current]:
                    if neighbour not in visited:
                        visited.add(neighbour)
                        queue.append(neighbour)
            unreachable = sorted(set(stations) - visited)
            if unreachable:
                preview = ", ".join(unreachable[:10])
                report.errors.append(
                    f"{len(unreachable)} station(s) unreachable from '{start}': {preview}"
                )
        return report

    # ----------------------------------------------------------------- updates
    def _find_station(self, name: str) -> Optional[dict]:
        for entry in self._data["stations"]:
            if entry["name"] == name:
                return entry
        return None

    @staticmethod
    def _validate_distance(distance) -> None:
        if isinstance(distance, bool) or not isinstance(distance, int) or distance <= 0:
            raise ValueError("distance must be a positive integer number of meters")

    def add_line(self, line_name: str, station_names: Sequence[str], distances: Sequence[int]) -> None:
        """Add a new line with an ordered station sequence and segment distances.

        Unknown stations are created; existing stations gain the new line.
        """
        line_name = line_name.strip()
        if not line_name:
            raise ValueError("line name must not be empty")
        for entry in self._data["connections"]:
            if entry["line"] == line_name:
                raise ValueError(f"Line '{line_name}' already exists")
        for entry in self._data["stations"]:
            if line_name in entry["lines"]:
                raise ValueError(f"Line '{line_name}' already exists")
        if len(station_names) < 2:
            raise ValueError("a line needs at least two stations")
        if len(set(station_names)) != len(station_names):
            raise ValueError("station sequence contains duplicates")
        if len(distances) != len(station_names) - 1:
            raise ValueError("number of distances must be one less than number of stations")
        for distance in distances:
            self._validate_distance(distance)

        for name in station_names:
            entry = self._find_station(name)
            if entry is None:
                self._data["stations"].append({"name": name, "lines": [line_name]})
            elif line_name not in entry["lines"]:
                entry["lines"].append(line_name)

        for index, distance in enumerate(distances):
            self._data["connections"].append({
                "source": station_names[index],
                "dest": station_names[index + 1],
                "distance": distance,
                "line": line_name,
            })

    def modify_station(
        self,
        old_name: str,
        new_name: Optional[str] = None,
        lines: Optional[Sequence[str]] = None,
    ) -> None:
        """Rename a station and/or replace its line list."""
        entry = self._find_station(old_name)
        if entry is None:
            raise KeyError(f"Station '{old_name}' does not exist")
        if new_name is not None and new_name != old_name:
            new_name = new_name.strip()
            if not new_name:
                raise ValueError("new station name must not be empty")
            if self._find_station(new_name) is not None:
                raise ValueError(f"Station '{new_name}' already exists")
            entry["name"] = new_name
            for conn in self._data["connections"]:
                if conn["source"] == old_name:
                    conn["source"] = new_name
                if conn["dest"] == old_name:
                    conn["dest"] = new_name
        if lines is not None:
            new_lines = list(lines)
            if not new_lines:
                raise ValueError("a station must belong to at least one line")
            entry["lines"] = new_lines

    def update_distance(self, source: str, dest: str, distance: int, line: Optional[str] = None) -> int:
        """Update the distance between two adjacent stations.

        Returns:
            The number of connection records updated.

        Raises:
            ValueError: if the distance is invalid or no connection exists.
        """
        self._validate_distance(distance)
        updated = 0
        for conn in self._data["connections"]:
            pair = {conn["source"], conn["dest"]}
            if pair == {source, dest} and (line is None or conn["line"] == line):
                conn["distance"] = distance
                updated += 1
        if updated == 0:
            raise ValueError(f"No connection found between '{source}' and '{dest}'")
        return updated

    def save(self, path: str = DATA_FILE_PATH) -> None:
        """Persist the current dataset to a JSON file."""
        save_subway_data(self._data, path)
