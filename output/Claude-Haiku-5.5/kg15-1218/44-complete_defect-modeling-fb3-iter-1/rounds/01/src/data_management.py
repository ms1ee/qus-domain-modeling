"""Data integrity checking and data update utilities for the subway dataset."""

from __future__ import annotations

import copy
import json
from collections import deque
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Set, Tuple

# Main lines that must be represented in the dataset (PRD section 4.1).
EXPECTED_MAIN_LINES: Tuple[str, ...] = (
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

# Distances above this value between adjacent stations are reported as suspicious.
MAX_REASONABLE_DISTANCE_M = 5000


@dataclass
class IntegrityReport:
    """Outcome of a data integrity check."""

    errors: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    statistics: Dict[str, int] = field(default_factory=dict)

    @property
    def is_valid(self) -> bool:
        """True when no errors were found (warnings are allowed)."""
        return not self.errors

    def to_text(self) -> str:
        """Render the report as human-readable text."""
        lines = ["=== Data Integrity Check ==="]
        for key, value in self.statistics.items():
            lines.append(f"{key}: {value}")
        if self.errors:
            lines.append(f"Errors ({len(self.errors)}):")
            lines.extend(f"  [ERROR] {msg}" for msg in self.errors)
        if self.warnings:
            lines.append(f"Warnings ({len(self.warnings)}):")
            lines.extend(f"  [WARN] {msg}" for msg in self.warnings)
        lines.append("Result: PASSED" if self.is_valid else "Result: FAILED")
        return "\n".join(lines)


def _is_positive_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value > 0


def check_data_integrity(data: Dict[str, Any]) -> IntegrityReport:
    """Run coverage, connectivity and distance checks on the dataset."""
    report = IntegrityReport()
    stations_raw = data.get("stations")
    connections_raw = data.get("connections")
    if not isinstance(stations_raw, list) or not isinstance(connections_raw, list):
        report.errors.append("Dataset must contain 'stations' and 'connections' lists")
        return report

    # Station coverage and duplicates.
    station_lines: Dict[str, List[str]] = {}
    for index, entry in enumerate(stations_raw):
        name = entry.get("name") if isinstance(entry, dict) else None
        if not isinstance(name, str) or not name:
            report.errors.append(f"Station entry #{index} has no valid name")
            continue
        if name in station_lines:
            report.errors.append(f"Duplicate station '{name}'")
            continue
        lines = entry.get("lines", [])
        if not isinstance(lines, list) or not lines:
            report.warnings.append(f"Station '{name}' is not assigned to any line")
            lines = []
        station_lines[name] = list(lines)

    # Connection checks.
    connection_lines: Set[str] = set()
    adjacency: Dict[str, Set[str]] = {}
    seen: Set[Tuple[frozenset, str]] = set()
    for index, conn in enumerate(connections_raw):
        if not isinstance(conn, dict) or not all(k in conn for k in ("source", "dest", "distance", "line")):
            report.errors.append(f"Connection #{index} is missing required fields")
            continue
        source, dest = conn["source"], conn["dest"]
        distance, line = conn["distance"], conn["line"]
        ok = True
        for role, name in (("source", source), ("dest", dest)):
            if name not in station_lines:
                report.errors.append(f"Connection #{index} references unknown {role} station '{name}'")
                ok = False
        if source == dest:
            report.errors.append(f"Connection #{index} connects station '{source}' to itself")
            ok = False
        if not _is_positive_int(distance):
            report.errors.append(f"Connection #{index} ({source} - {dest}) has invalid distance {distance!r}")
            ok = False
        elif distance > MAX_REASONABLE_DISTANCE_M:
            report.warnings.append(
                f"Connection {source} - {dest} on {line} has suspicious distance {distance} m"
            )
        for name in (source, dest):
            if name in station_lines and line not in station_lines[name]:
                report.warnings.append(f"Station '{name}' is not listed as serving line '{line}'")
        key = (frozenset((source, dest)), line)
        if key in seen:
            report.warnings.append(f"Duplicate connection {source} - {dest} on {line}")
        seen.add(key)
        connection_lines.add(line)
        if ok:
            adjacency.setdefault(source, set()).add(dest)
            adjacency.setdefault(dest, set()).add(source)

    # Every station must have at least one connection.
    for name in station_lines:
        if name not in adjacency:
            report.errors.append(f"Station '{name}' has no connections")

    # Coverage of main lines.
    for line in EXPECTED_MAIN_LINES:
        if line not in connection_lines:
            report.warnings.append(f"Main line '{line}' is not covered by any connection")

    # Connectivity of the network.
    if adjacency:
        start = next(iter(adjacency))
        visited = {start}
        queue = deque([start])
        while queue:
            current = queue.popleft()
            for neighbour in adjacency.get(current, ()):
                if neighbour not in visited:
                    visited.add(neighbour)
                    queue.append(neighbour)
        unreachable = set(adjacency) - visited
        if unreachable:
            report.warnings.append(
                f"{len(unreachable)} station(s) are disconnected from the main network"
            )

    report.statistics = {
        "stations": len(station_lines),
        "connections": len(connections_raw),
        "lines": len(connection_lines),
    }
    return report


class SubwayDataManager:
    """Mutable wrapper around the dataset supporting line, station and distance updates."""

    def __init__(self, data: Dict[str, Any]) -> None:
        self.data = copy.deepcopy(data)
        self.data.setdefault("stations", [])
        self.data.setdefault("connections", [])

    def _find_station(self, name: str) -> Optional[Dict[str, Any]]:
        for entry in self.data["stations"]:
            if entry.get("name") == name:
                return entry
        return None

    def _line_exists(self, line_name: str) -> bool:
        return any(conn.get("line") == line_name for conn in self.data["connections"])

    def add_line(self, line_name: str, station_names: List[str], distances: List[int]) -> None:
        """Add a new line described by its ordered stations and segment distances.

        Raises:
            ValueError: If the line already exists or the input is inconsistent.
        """
        if not line_name:
            raise ValueError("Line name must not be empty")
        if self._line_exists(line_name):
            raise ValueError(f"Line '{line_name}' already exists")
        if len(station_names) < 2:
            raise ValueError("A line needs at least two stations")
        if len(set(station_names)) != len(station_names):
            raise ValueError("Station names on a line must be unique")
        if len(distances) != len(station_names) - 1:
            raise ValueError("Number of distances must be one less than number of stations")
        for distance in distances:
            if not _is_positive_int(distance):
                raise ValueError(f"Invalid distance {distance!r}; distances must be positive integers")

        for name in station_names:
            entry = self._find_station(name)
            if entry is None:
                entry = {"name": name, "lines": []}
                self.data["stations"].append(entry)
            if line_name not in entry["lines"]:
                entry["lines"].append(line_name)

        for index, distance in enumerate(distances):
            self.data["connections"].append(
                {
                    "source": station_names[index],
                    "dest": station_names[index + 1],
                    "distance": distance,
                    "line": line_name,
                }
            )

    def update_station(self, name: str, new_name: Optional[str] = None, lines: Optional[List[str]] = None) -> None:
        """Rename a station and/or replace its line list.

        Raises:
            KeyError: If the station does not exist.
            ValueError: If the new name is already in use.
        """
        entry = self._find_station(name)
        if entry is None:
            raise KeyError(f"Station '{name}' does not exist")
        if lines is not None:
            entry["lines"] = list(lines)
        if new_name and new_name != name:
            if self._find_station(new_name) is not None:
                raise ValueError(f"Station '{new_name}' already exists")
            entry["name"] = new_name
            for conn in self.data["connections"]:
                if conn.get("source") == name:
                    conn["source"] = new_name
                if conn.get("dest") == name:
                    conn["dest"] = new_name

    def update_distance(self, source: str, dest: str, distance: int, line: Optional[str] = None) -> int:
        """Update the distance between two adjacent stations.

        Returns:
            The number of connections updated.

        Raises:
            ValueError: If the distance is not a positive integer.
            KeyError: If no matching connection exists.
        """
        if not _is_positive_int(distance):
            raise ValueError("Distance must be a positive integer")
        pair = {source, dest}
        updated = 0
        for conn in self.data["connections"]:
            if {conn.get("source"), conn.get("dest")} == pair and (line is None or conn.get("line") == line):
                conn["distance"] = distance
                updated += 1
        if updated == 0:
            raise KeyError(f"No connection found between '{source}' and '{dest}'")
        return updated

    def to_dict(self) -> Dict[str, Any]:
        """Return a deep copy of the current dataset."""
        return copy.deepcopy(self.data)

    def save(self, path: str) -> None:
        """Write the dataset to a JSON file."""
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(self.data, fh, ensure_ascii=False, indent=2)
