"""Data management: integrity checks and data update operations.

All update operations work on an in-memory copy of the dataset. Call
``save`` to persist the changes to disk.
"""

from __future__ import annotations

import copy
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence, Set, Tuple

from data_loader import DATA_FILE_PATH, save_subway_data

REQUIRED_MAIN_LINES: Tuple[str, ...] = (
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

PLAUSIBLE_MIN_DISTANCE_METERS: float = 100.0
PLAUSIBLE_MAX_DISTANCE_METERS: float = 5000.0


@dataclass
class IntegrityReport:
    """Result of a data integrity check."""

    errors: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)

    @property
    def passed(self) -> bool:
        """True if no errors were found (warnings are allowed)."""
        return not self.errors

    def render(self) -> str:
        """Render the report as human-readable text."""
        lines = ["Data integrity check"]
        if not self.errors and not self.warnings:
            lines.append("  No issues found.")
        for message in self.errors:
            lines.append(f"  [ERROR] {message}")
        for message in self.warnings:
            lines.append(f"  [WARNING] {message}")
        lines.append("Result: PASSED" if self.passed else "Result: FAILED")
        return "\n".join(lines)


def _clean(value: object) -> str:
    if value is None:
        return ""
    return " ".join(str(value).split())


def _is_number(value: object) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


class DataManager:
    """Maintains the subway dataset and performs integrity checks."""

    def __init__(self, data: dict) -> None:
        if not isinstance(data, dict):
            raise TypeError("Dataset must be a dictionary")
        self.data: Dict[str, object] = copy.deepcopy(data)
        self.data.setdefault("stations", [])
        self.data.setdefault("connections", [])

    @property
    def stations(self) -> List[dict]:
        """The station entries of the dataset."""
        return self.data["stations"]  # type: ignore[return-value]

    @property
    def connections(self) -> List[dict]:
        """The connection entries of the dataset."""
        return self.data["connections"]  # type: ignore[return-value]

    def _find_station(self, name: str) -> Optional[dict]:
        for entry in self.stations:
            if entry.get("name") == name:
                return entry
        return None

    def _line_exists(self, line: str) -> bool:
        for entry in self.stations:
            if line in (entry.get("lines") or []):
                return True
        return any(conn.get("line") == line for conn in self.connections)

    # ----- update operations ------------------------------------------------
    def add_line(
        self,
        line_name: str,
        station_names: Sequence[str],
        distances: Sequence[float],
    ) -> None:
        """Add a new line as an ordered sequence of stations.

        Args:
            line_name: Name of the new line.
            station_names: Ordered station names of the line (at least two).
            distances: Distances in meters between consecutive stations.

        Raises:
            ValueError: On duplicate line, invalid sequence or distances.
        """
        line_name = _clean(line_name)
        names = [_clean(n) for n in station_names]
        if not line_name:
            raise ValueError("Line name must not be empty")
        if self._line_exists(line_name):
            raise ValueError(f"Line '{line_name}' already exists")
        if len(names) < 2:
            raise ValueError("A line needs at least two stations")
        if len(set(names)) != len(names):
            raise ValueError("A line cannot contain duplicate stations")
        if len(distances) != len(names) - 1:
            raise ValueError("Number of distances must be one less than stations")
        for distance in distances:
            if not _is_number(distance) or distance <= 0:
                raise ValueError(f"Invalid distance: {distance!r}")

        for name in names:
            entry = self._find_station(name)
            if entry is None:
                self.stations.append({"name": name, "lines": [line_name]})
            elif line_name not in entry.setdefault("lines", []):
                entry["lines"].append(line_name)

        for index, distance in enumerate(distances):
            self.connections.append(
                {
                    "source": names[index],
                    "dest": names[index + 1],
                    "distance": distance,
                    "line": line_name,
                }
            )

    def modify_station(
        self,
        name: str,
        new_name: Optional[str] = None,
        lines: Optional[Sequence[str]] = None,
    ) -> None:
        """Rename a station and/or replace its line membership.

        Raises:
            KeyError: If the station does not exist.
            ValueError: If the new name is already used.
        """
        entry = self._find_station(name)
        if entry is None:
            raise KeyError(f"Unknown station '{name}'")
        if lines is not None:
            entry["lines"] = [_clean(line) for line in lines]
        if new_name is not None:
            new_name = _clean(new_name)
            if new_name and new_name != name:
                if self._find_station(new_name) is not None:
                    raise ValueError(f"Station '{new_name}' already exists")
                entry["name"] = new_name
                for conn in self.connections:
                    if conn.get("source") == name:
                        conn["source"] = new_name
                    if conn.get("dest") == name:
                        conn["dest"] = new_name

    def update_distance(
        self,
        source: str,
        dest: str,
        distance: float,
        line: Optional[str] = None,
    ) -> int:
        """Update the distance of the connection(s) between two stations.

        Returns:
            The number of connections updated.

        Raises:
            ValueError: If the distance is not positive.
            KeyError: If no matching connection exists.
        """
        if not _is_number(distance) or distance <= 0:
            raise ValueError("Distance must be a positive number")
        matched = [
            conn
            for conn in self.connections
            if {conn.get("source"), conn.get("dest")} == {source, dest}
            and (line is None or conn.get("line") == line)
        ]
        if not matched:
            raise KeyError(f"No connection between '{source}' and '{dest}'")
        for conn in matched:
            conn["distance"] = distance
        return len(matched)

    def save(self, path: str = DATA_FILE_PATH) -> None:
        """Persist the dataset to a JSON file."""
        save_subway_data(self.data, path)

    # ----- integrity checks -------------------------------------------------
    def check_integrity(self) -> IntegrityReport:
        """Check station coverage, connection consistency and distance accuracy."""
        report = IntegrityReport()
        if not self.stations:
            report.errors.append("No stations defined in dataset")
            return report
        if not self.connections:
            report.errors.append("No connections defined in dataset")

        # Station data checks.
        station_lines: Dict[str, List[str]] = {}
        for entry in self.stations:
            name = _clean(entry.get("name"))
            if not name:
                report.errors.append("A station entry has no name")
                continue
            if name in station_lines:
                report.errors.append(f"Duplicate station name '{name}'")
                continue
            station_lines[name] = [_clean(line) for line in (entry.get("lines") or [])]
            if not station_lines[name]:
                report.warnings.append(f"Station '{name}' has no lines")

        # Coverage of main lines.
        served_lines: Set[str] = {line for lines in station_lines.values() for line in lines}
        for line in REQUIRED_MAIN_LINES:
            if line not in served_lines:
                report.warnings.append(
                    f"Coverage: main line '{line}' has no stations in the dataset"
                )

        # Connection checks.
        adjacency: Dict[str, Set[str]] = {name: set() for name in station_lines}
        seen: Dict[Tuple[frozenset, str], object] = {}
        lines_with_connections: Set[str] = set()
        for index, conn in enumerate(self.connections, start=1):
            src = _clean(conn.get("source"))
            dst = _clean(conn.get("dest"))
            line = _clean(conn.get("line"))
            distance = conn.get("distance")
            label = f"connection #{index} ({src} - {dst}, {line})"

            if src not in station_lines or dst not in station_lines:
                report.errors.append(f"{label}: endpoint is not a defined station")
                continue
            if src == dst:
                report.errors.append(f"{label}: connects a station to itself")
                continue
            if line not in station_lines[src] or line not in station_lines[dst]:
                report.warnings.append(f"{label}: line is not served by both endpoints")
            if not _is_number(distance) or distance <= 0:
                report.errors.append(f"{label}: invalid distance {distance!r}")
                continue
            if not (PLAUSIBLE_MIN_DISTANCE_METERS <= distance <= PLAUSIBLE_MAX_DISTANCE_METERS):
                report.warnings.append(
                    f"Accuracy: {label}: distance {distance} m outside plausible range"
                )

            key = (frozenset((src, dst)), line)
            if key in seen:
                if seen[key] != distance:
                    report.warnings.append(
                        f"Consistency: {label}: conflicting distances {seen[key]} and {distance}"
                    )
                else:
                    report.warnings.append(f"Consistency: {label}: duplicate connection")
            else:
                seen[key] = distance

            adjacency[src].add(dst)
            adjacency[dst].add(src)
            lines_with_connections.add(line)

        for name in station_lines:
            if not adjacency[name]:
                report.warnings.append(f"Connectivity: station '{name}' has no connections")
        for line in sorted(served_lines - lines_with_connections):
            report.warnings.append(f"Connectivity: line '{line}' has no connections")

        # Network connectivity.
        if station_lines:
            start = next(iter(station_lines))
            visited = {start}
            stack = [start]
            while stack:
                current = stack.pop()
                for neighbour in adjacency.get(current, ()):
                    if neighbour not in visited:
                        visited.add(neighbour)
                        stack.append(neighbour)
            unreachable = [name for name in station_lines if name not in visited]
            if unreachable:
                sample = ", ".join(unreachable[:5])
                report.warnings.append(
                    f"Connectivity: {len(unreachable)} station(s) unreachable from "
                    f"'{start}', e.g. {sample}"
                )
        return report
