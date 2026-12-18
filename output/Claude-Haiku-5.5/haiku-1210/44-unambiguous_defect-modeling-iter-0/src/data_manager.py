"""Data management: integrity checks and updates of the subway dataset."""

import copy
import json
from collections import Counter, deque
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional

from data_loader import DATA_FILE_PATH, build_graph, load_subway_data
from models import Graph

MAIN_LINES = [
    "Line 1", "Line 2", "Line 4", "Line 5", "Line 6", "Line 8", "Line 10",
    "Line 13", "Line 14", "Line 15", "Changping Line", "Yizhuang Line",
    "Fangshan Line", "Airport Line",
]
MIN_STATIONS_PER_MAIN_LINE = 2
MIN_PLAUSIBLE_DISTANCE_M = 100
MAX_PLAUSIBLE_DISTANCE_M = 10000


@dataclass
class IntegrityReport:
    """Outcome of a data integrity check."""

    errors: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)

    @property
    def passed(self) -> bool:
        """The check passes when no errors were found (warnings are allowed)."""
        return not self.errors

    def format(self) -> str:
        """Render the report as human-readable text."""
        lines = [f"Data integrity check: {'PASSED' if self.passed else 'FAILED'}"]
        lines.append(f"Errors ({len(self.errors)}):")
        lines.extend(f"  - {item}" for item in self.errors)
        if not self.errors:
            lines.append("  (none)")
        lines.append(f"Warnings ({len(self.warnings)}):")
        lines.extend(f"  - {item}" for item in self.warnings)
        if not self.warnings:
            lines.append("  (none)")
        return "\n".join(lines)


class DataManager:
    """Owns the raw subway dataset and the graph built from it.

    Supports integrity checks and data updates (adding lines, modifying
    stations, updating distances). Every successful update rebuilds the graph;
    failed updates roll back the dataset.
    """

    def __init__(self, data: Optional[Dict[str, Any]] = None,
                 source_file: str = DATA_FILE_PATH) -> None:
        if data is None:
            data = load_subway_data(source_file)
        self.source_file = source_file
        self.data: Dict[str, Any] = copy.deepcopy(data)
        self.graph: Graph = build_graph(self.data)
        self.last_check_passed = False

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------
    def _apply(self, change: Callable[[Dict[str, Any]], None]) -> None:
        """Apply a change to the dataset, rebuild the graph, or roll back."""
        backup = copy.deepcopy(self.data)
        try:
            change(self.data)
            self.graph = build_graph(self.data)
        except Exception as exc:
            self.data = backup
            raise ValueError(f"Update rejected: {exc}") from exc

    @staticmethod
    def _is_positive_int(value: Any) -> bool:
        return isinstance(value, int) and not isinstance(value, bool) and value > 0

    # ------------------------------------------------------------------
    # Data updates
    # ------------------------------------------------------------------
    def add_line(self, line_name: str, station_names: List[str],
                 distances: List[int]) -> None:
        """Add a new line with its ordered stations and inter-station distances.

        Args:
            line_name: Name of the new line.
            station_names: Ordered station names along the line. Existing
                stations gain the new line; unknown stations are created.
            distances: Distances in meters between consecutive stations.
        """
        line_name = (line_name or "").strip()
        if not line_name:
            raise ValueError("Line name must not be empty")
        existing = {line.lower() for line in self.graph.all_lines()}
        if line_name.lower() in existing:
            raise ValueError(f"Line '{line_name}' already exists")
        names = [name.strip() for name in station_names]
        if len(names) < 2:
            raise ValueError("A line needs at least two stations")
        if any(not name for name in names):
            raise ValueError("Station names must not be empty")
        if len(set(names)) != len(names):
            raise ValueError("Duplicate station names in line definition")
        if len(distances) != len(names) - 1:
            raise ValueError("Exactly one distance per adjacent station pair is required")
        for distance in distances:
            if not self._is_positive_int(distance):
                raise ValueError("Distances must be positive integers (meters)")

        def change(data: Dict[str, Any]) -> None:
            index = {entry["name"]: entry for entry in data["stations"]}
            for name in names:
                if name in index:
                    lines = index[name].setdefault("lines", [])
                    if line_name not in lines:
                        lines.append(line_name)
                else:
                    entry = {"name": name, "lines": [line_name]}
                    data["stations"].append(entry)
                    index[name] = entry
            for source, dest, distance in zip(names, names[1:], distances):
                data["connections"].append({
                    "source": source, "dest": dest,
                    "distance": distance, "line": line_name})

        self._apply(change)

    def modify_station(self, old_name: str, new_name: Optional[str] = None,
                       add_lines: List[str] = (),
                       remove_lines: List[str] = ()) -> None:
        """Rename a station and/or change the lines serving it."""
        if not self.graph.has_station(old_name):
            raise ValueError(f"Station '{old_name}' does not exist")
        target = new_name.strip() if new_name else None
        if target and target != old_name and self.graph.has_station(target):
            raise ValueError(f"Station '{target}' already exists")

        def change(data: Dict[str, Any]) -> None:
            entry = next((e for e in data["stations"] if e.get("name") == old_name), None)
            if entry is None:
                entry = {"name": old_name, "lines": []}
                data["stations"].append(entry)
            if target and target != old_name:
                entry["name"] = target
                for conn in data["connections"]:
                    if conn.get("source") == old_name:
                        conn["source"] = target
                    if conn.get("dest") == old_name:
                        conn["dest"] = target
            lines = entry.setdefault("lines", [])
            for line in add_lines:
                if line and line not in lines:
                    lines.append(line)
            for line in remove_lines:
                if line in lines:
                    lines.remove(line)

        self._apply(change)

    def update_distance(self, source: str, dest: str, distance: int,
                        line: Optional[str] = None) -> None:
        """Update the distance of the connection(s) between two stations."""
        if not self._is_positive_int(distance):
            raise ValueError("Distance must be a positive integer (meters)")
        indices = [
            i for i, conn in enumerate(self.data["connections"])
            if {conn.get("source"), conn.get("dest")} == {source, dest}
            and (line is None or conn.get("line") == line)
        ]
        if not indices:
            raise ValueError(f"No connection between '{source}' and '{dest}'")

        def change(data: Dict[str, Any]) -> None:
            for i in indices:
                data["connections"][i]["distance"] = distance

        self._apply(change)

    def save(self, path: Optional[str] = None) -> None:
        """Write the current dataset to a JSON file."""
        target = path or self.source_file
        with open(target, "w", encoding="utf-8") as handle:
            json.dump(self.data, handle, ensure_ascii=False, indent=2)

    # ------------------------------------------------------------------
    # Integrity checks
    # ------------------------------------------------------------------
    def check_integrity(self) -> IntegrityReport:
        """Run station coverage, connection integrity and distance checks."""
        report = IntegrityReport()
        stations = self.data.get("stations", [])
        connections = self.data.get("connections", [])

        # 1. Station data and main-line coverage.
        station_lines: Dict[str, List[str]] = {}
        for entry in stations:
            name = entry.get("name") if isinstance(entry, dict) else None
            if not isinstance(name, str) or not name.strip():
                report.errors.append("Station entry with missing or empty name")
                continue
            if name in station_lines:
                report.errors.append(f"Duplicate station name: '{name}'")
                continue
            lines = entry.get("lines")
            if not isinstance(lines, list) or not lines:
                report.errors.append(f"Station '{name}' has no line assignment")
                lines = []
            station_lines[name] = list(lines)

        line_counts = Counter(line for lines in station_lines.values() for line in lines)
        for line in MAIN_LINES:
            count = line_counts.get(line, 0)
            if count == 0:
                report.errors.append(f"Main line '{line}' has no stations in the dataset")
            elif count < MIN_STATIONS_PER_MAIN_LINE:
                report.warnings.append(
                    f"Main line '{line}' has only {count} station(s) in the dataset")

        # 2. Connection integrity and 3. distance accuracy.
        adjacency: Dict[str, set] = {name: set() for name in station_lines}
        seen = set()
        connected = set()
        for index, conn in enumerate(connections, 1):
            label = f"connection #{index}"
            if not isinstance(conn, dict):
                report.errors.append(f"{label}: entry is not an object")
                continue
            source, dest = conn.get("source"), conn.get("dest")
            line, distance = conn.get("line"), conn.get("distance")
            if not isinstance(source, str) or not isinstance(dest, str):
                report.errors.append(f"{label}: missing source or dest")
                continue
            for endpoint in (source, dest):
                if endpoint not in station_lines:
                    report.errors.append(
                        f"{label}: station '{endpoint}' is not defined in station data")
            if source == dest:
                report.errors.append(f"{label}: connects station '{source}' to itself")
            if not line:
                report.errors.append(f"{label}: missing line name")
            if isinstance(distance, bool) or not isinstance(distance, (int, float)):
                report.errors.append(f"{label}: distance is not numeric")
            elif distance <= 0:
                report.errors.append(f"{label}: distance must be positive, got {distance}")
            elif not MIN_PLAUSIBLE_DISTANCE_M <= distance <= MAX_PLAUSIBLE_DISTANCE_M:
                report.warnings.append(
                    f"{label}: distance {distance} m is outside the plausible range "
                    f"{MIN_PLAUSIBLE_DISTANCE_M}-{MAX_PLAUSIBLE_DISTANCE_M} m")
            if line:
                for endpoint in (source, dest):
                    if endpoint in station_lines and line not in station_lines[endpoint]:
                        report.warnings.append(
                            f"{label}: line '{line}' is not listed for station '{endpoint}'")
            key = (frozenset((source, dest)), line)
            if key in seen:
                report.warnings.append(
                    f"{label}: duplicate connection {source} - {dest} on {line}")
            seen.add(key)
            if source in adjacency and dest in adjacency:
                adjacency[source].add(dest)
                adjacency[dest].add(source)
            connected.update((source, dest))

        for name in station_lines:
            if name not in connected:
                report.warnings.append(f"Station '{name}' has no connections")

        # Connectivity of the network.
        visited = set()
        components = 0
        for start in station_lines:
            if start in visited:
                continue
            components += 1
            queue = deque([start])
            visited.add(start)
            while queue:
                node = queue.popleft()
                for neighbour in adjacency[node]:
                    if neighbour not in visited:
                        visited.add(neighbour)
                        queue.append(neighbour)
        if components > 1:
            report.warnings.append(f"Network has {components} disconnected components")

        self.last_check_passed = report.passed
        return report
