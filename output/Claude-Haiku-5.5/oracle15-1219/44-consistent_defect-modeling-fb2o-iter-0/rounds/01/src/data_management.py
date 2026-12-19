"""
Data integrity checking and data update utilities.

``DataIntegrityChecker`` validates the raw subway dataset (coverage of main
lines, connection integrity, distance accuracy). ``DataManager`` supports
adding lines, modifying stations, and updating distances on a working copy of
the dataset.
"""

from __future__ import annotations

import copy
import json

from models import SubwayNetwork

# Main lines that must be represented in the dataset (PRD section 4.1).
REQUIRED_MAIN_LINES = [
    "Line 1", "Line 2", "Line 4", "Line 5", "Line 6", "Line 8", "Line 10",
    "Line 13", "Line 14", "Line 15", "Changping Line", "Yizhuang Line",
    "Fangshan Line", "Airport Line",
]

# Representative stations that must exist for coverage validation.
REPRESENTATIVE_STATIONS = {
    "Line 1": "Pingguoyuan",
    "Line 2": "Xizhimen",
    "Line 4": "Anheqiao North",
    "Line 5": "Songjiazhuang",
    "Line 6": "Beihai North",
    "Line 8": "Zhushikou",
}

# Largest plausible distance between two adjacent stations, in meters.
MAX_SEGMENT_DISTANCE_M = 10000


class DataIntegrityChecker:
    """Validate the raw subway dataset.

    Attributes:
        passed: True when no blocking issues were found.
        issues: List of blocking problems.
        warnings: List of non-blocking observations.
    """

    def __init__(self, data: dict) -> None:
        self.data = data
        self.passed = False
        self.issues: list[str] = []
        self.warnings: list[str] = []

    def run(self) -> "DataIntegrityChecker":
        """Execute all checks and return self."""
        self.issues = []
        self.warnings = []
        stations = self.data.get("stations")
        connections = self.data.get("connections")
        if not isinstance(stations, list) or not isinstance(connections, list):
            self.issues.append("dataset must contain 'stations' and 'connections' lists")
            self.passed = False
            return self

        # ---- station data and line coverage
        names: set = set()
        station_lines: dict = {}
        line_coverage: dict = {}
        for station in stations:
            name = station.get("name")
            if not name:
                self.issues.append("a station record has no name")
                continue
            if name in names:
                self.warnings.append(f"station '{name}' is listed more than once")
            names.add(name)
            lines = list(station.get("lines", []))
            station_lines.setdefault(name, set()).update(lines)
            for line in lines:
                line_coverage[line] = line_coverage.get(line, 0) + 1

        for line in REQUIRED_MAIN_LINES:
            if line not in line_coverage:
                self.issues.append(f"main line '{line}' has no stations in the data")
        for line, representative in REPRESENTATIVE_STATIONS.items():
            if representative not in names:
                self.issues.append(f"representative station '{representative}' of {line} is missing")

        # ---- connection integrity and distance accuracy
        pairs: set = set()
        seen: set = set()
        adjacency: dict = {name: set() for name in names}
        for index, connection in enumerate(connections):
            try:
                src = connection["source"]
                dst = connection["dest"]
                distance = connection["distance"]
                line = connection["line"]
            except (KeyError, TypeError):
                self.issues.append(f"connection #{index} is missing required fields")
                continue
            if src not in names or dst not in names:
                self.issues.append(f"connection {src} -> {dst} references an unknown station")
                continue
            if isinstance(distance, bool) or not isinstance(distance, int):
                self.issues.append(f"connection {src} -> {dst} has a non-integer distance")
                continue
            if distance <= 0 or distance > MAX_SEGMENT_DISTANCE_M:
                self.issues.append(
                    f"connection {src} -> {dst} has implausible distance {distance} m"
                )
                continue
            if line not in station_lines.get(src, set()) or line not in station_lines.get(dst, set()):
                self.warnings.append(f"connection {src} -> {dst} on '{line}' is not served by both stations")
            key = (src, dst, line)
            if key in seen:
                self.warnings.append(f"duplicate connection {src} -> {dst} on '{line}'")
            seen.add(key)
            pairs.add((src, dst))
            adjacency[src].add(dst)
            adjacency[dst].add(src)

        one_way = [pair for pair in pairs if (pair[1], pair[0]) not in pairs]
        if one_way:
            self.warnings.append(f"{len(one_way)} connection(s) have no reverse direction")

        # ---- connectivity
        if names:
            start = min(names)
            visited = {start}
            frontier = [start]
            while frontier:
                current = frontier.pop()
                for neighbour in adjacency.get(current, ()):
                    if neighbour not in visited:
                        visited.add(neighbour)
                        frontier.append(neighbour)
            unreachable = sorted(names - visited)
            if unreachable:
                sample = ", ".join(unreachable[:10])
                self.issues.append(f"{len(unreachable)} station(s) are not connected to the network: {sample}")

        self.passed = not self.issues
        return self

    def report(self) -> str:
        """Return a human-readable summary of the check results."""
        lines = [f"Data integrity check: {'PASSED' if self.passed else 'FAILED'}"]
        for issue in self.issues:
            lines.append(f"  [ERROR] {issue}")
        for warning in self.warnings:
            lines.append(f"  [WARN]  {warning}")
        if not self.issues and not self.warnings:
            lines.append("  No issues found.")
        return "\n".join(lines)


class DataManager:
    """Update operations on a working copy of the subway dataset."""

    def __init__(self, data: dict) -> None:
        self.data = copy.deepcopy(data)
        self.data.setdefault("stations", [])
        self.data.setdefault("connections", [])

    def _station(self, name: str):
        for station in self.data["stations"]:
            if station.get("name") == name:
                return station
        return None

    def _add_connection(self, source: str, dest: str, distance: int, line: str) -> None:
        for connection in self.data["connections"]:
            if connection["source"] == source and connection["dest"] == dest and connection["line"] == line:
                connection["distance"] = distance
                return
        self.data["connections"].append({"source": source, "dest": dest, "distance": distance, "line": line})

    def add_line(self, line_name: str, station_names: list, distances: list) -> None:
        """Add a new line through the given ordered stations (bidirectional)."""
        line_name = str(line_name).strip()
        names = [str(name).strip() for name in station_names]
        if not line_name:
            raise ValueError("line name must not be empty")
        for station in self.data["stations"]:
            if line_name in station.get("lines", []):
                raise ValueError(f"line '{line_name}' already exists")
        if len(names) < 2:
            raise ValueError("a line needs at least two stations")
        if len(set(names)) != len(names):
            raise ValueError("a line cannot visit the same station twice")
        if len(distances) != len(names) - 1:
            raise ValueError("number of distances must equal number of stations minus one")

        for name in names:
            station = self._station(name)
            if station is None:
                self.data["stations"].append({"name": name, "lines": [line_name]})
            elif line_name not in station.setdefault("lines", []):
                station["lines"].append(line_name)

        for first, second, distance in zip(names, names[1:], distances):
            distance = int(distance)
            if distance <= 0:
                raise ValueError("distances must be positive")
            self._add_connection(first, second, distance, line_name)
            self._add_connection(second, first, distance, line_name)

    def modify_station(self, name: str, new_name: str = None, lines: list = None) -> dict:
        """Rename a station and/or replace its line list."""
        station = self._station(name)
        if station is None:
            raise ValueError(f"station '{name}' does not exist")
        if new_name and new_name != name:
            if self._station(new_name) is not None:
                raise ValueError(f"station '{new_name}' already exists")
            station["name"] = new_name
            for connection in self.data["connections"]:
                if connection["source"] == name:
                    connection["source"] = new_name
                if connection["dest"] == name:
                    connection["dest"] = new_name
        if lines is not None:
            station["lines"] = list(lines)
        return station

    def update_distance(self, source: str, dest: str, distance: int, bidirectional: bool = True) -> int:
        """Update the distance of an existing connection; returns number updated."""
        distance = int(distance)
        if distance <= 0:
            raise ValueError("distance must be positive")
        updated = 0
        for connection in self.data["connections"]:
            forward = connection["source"] == source and connection["dest"] == dest
            backward = bidirectional and connection["source"] == dest and connection["dest"] == source
            if forward or backward:
                connection["distance"] = distance
                updated += 1
        if updated == 0:
            raise ValueError(f"no connection between '{source}' and '{dest}'")
        return updated

    def to_network(self) -> SubwayNetwork:
        """Build a ``SubwayNetwork`` from the current working copy."""
        return SubwayNetwork(self.data)

    def save(self, path: str) -> None:
        """Write the working copy to a JSON file."""
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(self.data, handle, ensure_ascii=False, indent=2)
