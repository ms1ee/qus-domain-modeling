"""Subway network management: station registry, graph construction,
integrity checks and data update operations."""

from __future__ import annotations

import copy
import math
from collections import deque
from dataclasses import dataclass, field
from typing import Any, Optional

from src.data_loader import DATA_FILE_PATH, load_subway_data, save_subway_data
from src.models import Edge, Graph

# Main lines that must be represented in the dataset.
MAIN_LINES = [
    "Line 1", "Line 2", "Line 4", "Line 5", "Line 6", "Line 8", "Line 10",
    "Line 13", "Line 14", "Line 15", "Changping Line", "Yizhuang Line",
    "Fangshan Line", "Airport Line",
]
# Representative stations that should exist in the dataset.
REPRESENTATIVE_STATIONS = ["西直门", "东直门", "建国门", "国贸", "西单", "东单", "苹果园", "西二旗"]
# Plausible bounds for an inter-station distance in meters.
MIN_REASONABLE_DISTANCE_M = 100
MAX_REASONABLE_DISTANCE_M = 5000


def _is_valid_distance(value: Any) -> bool:
    """Return True for a finite, positive, numeric distance."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    return math.isfinite(value) and value > 0


@dataclass
class IntegrityReport:
    """Result of a data integrity check."""

    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @property
    def is_ok(self) -> bool:
        """True when no errors were found (warnings are allowed)."""
        return not self.errors

    def to_lines(self) -> list[str]:
        """Return a printable representation of the report."""
        lines = [f"ERROR: {msg}" for msg in self.errors]
        lines += [f"WARNING: {msg}" for msg in self.warnings]
        status = "PASSED" if self.is_ok else "FAILED"
        lines.append(
            f"Data integrity check {status}: {len(self.errors)} error(s), {len(self.warnings)} warning(s)"
        )
        return lines


class SubwayNetwork:
    """Holds the Beijing Subway dataset and the derived weighted graph.

    Station numbers are assigned here (sorted by name, starting at 1) and the
    ``Graph`` is built from them. Call ``rebuild`` after manual edits of the
    underlying data; the update methods do this automatically.
    """

    def __init__(self, data: Optional[dict[str, Any]] = None, data_path: Optional[str] = None) -> None:
        if data is None:
            data = load_subway_data(data_path or DATA_FILE_PATH)
        self.name = "Beijing Subway"
        self.data_source = data_path or DATA_FILE_PATH
        self.data_version = str(data.get("version", "1.0"))
        self._stations: list[dict[str, Any]] = copy.deepcopy(data.get("stations", []))
        self._connections: list[dict[str, Any]] = copy.deepcopy(data.get("connections", []))

        self.station_to_number: dict[str, int] = {}
        self.number_to_station: dict[int, str] = {}
        self.lines: dict[str, list[str]] = {}
        self.graph = Graph()
        self._casefold_index: dict[str, str] = {}
        self.rebuild()

    # ------------------------------------------------------------------ #
    # Graph construction
    # ------------------------------------------------------------------ #
    def rebuild(self) -> None:
        """Rebuild station numbers, the station-line map and the graph."""
        station_lines: dict[str, list[str]] = {}
        for record in self._stations:
            lines_for = station_lines.setdefault(record["name"], [])
            for line in record.get("lines", []):
                if line not in lines_for:
                    lines_for.append(line)

        valid_connections: list[dict[str, Any]] = []
        for conn in self._connections:
            src, dst, line = conn["source"], conn["dest"], conn["line"]
            for name in (src, dst):
                lines_for = station_lines.setdefault(name, [])
                if line not in lines_for:
                    lines_for.append(line)
            if src != dst and _is_valid_distance(conn.get("distance")):
                valid_connections.append(conn)

        names = sorted(station_lines)
        self.station_to_number = {name: idx for idx, name in enumerate(names, start=1)}
        self.number_to_station = {idx: name for name, idx in self.station_to_number.items()}
        self._casefold_index = {name.casefold(): name for name in names}

        graph = Graph()
        for name in names:
            number = self.station_to_number[name]
            graph.add_node(number)
            graph.set_station_lines(name, station_lines[name])
        for conn in valid_connections:
            graph.add_edge(
                Edge(
                    self.station_to_number[conn["source"]],
                    self.station_to_number[conn["dest"]],
                    conn["distance"],
                    conn["line"],
                )
            )
        self.graph = graph

        self.lines = {}
        for name in names:
            for line in station_lines[name]:
                self.lines.setdefault(line, []).append(name)

    # ------------------------------------------------------------------ #
    # Lookup helpers
    # ------------------------------------------------------------------ #
    def station_names(self) -> list[str]:
        """Return all station names in sorted order."""
        return sorted(self.station_to_number)

    def line_names(self) -> list[str]:
        """Return all line names in sorted order."""
        return sorted(self.lines)

    def stations_on_line(self, line: str) -> list[str]:
        """Return the names of stations served by ``line``."""
        return list(self.lines.get(line, []))

    def lines_of(self, station: str) -> list[str]:
        """Return the lines serving ``station`` (empty if unknown)."""
        number = self.station_to_number.get(station)
        if number is None:
            return []
        return list(self.graph.station_lines.get(self.number_to_station[number], []))

    def is_transfer_station(self, station: str) -> bool:
        """Return True if the station is served by more than one line."""
        return len(self.lines_of(station)) > 1

    def transfer_stations(self) -> list[str]:
        """Return all interchange stations in sorted order."""
        return [name for name in self.station_names() if self.is_transfer_station(name)]

    def standardize_station_name(self, raw: Optional[str]) -> Optional[str]:
        """Map user input to an official station name.

        Accepts exact names, names with a trailing "站", and case-insensitive
        matches. Returns None if the station is unknown.
        """
        if raw is None:
            return None
        text = str(raw).strip()
        if not text:
            return None
        if text in self.station_to_number:
            return text
        if text.endswith("站"):
            base = text[:-1].strip()
            if base in self.station_to_number:
                return base
        return self._casefold_index.get(text.casefold())

    def number_of(self, station: str) -> int:
        """Return the station number of an official station name.

        Raises:
            KeyError: If the station is unknown.
        """
        return self.station_to_number[station]

    def name_of(self, number: int) -> str:
        """Return the official station name for a station number."""
        return self.number_to_station[number]

    def _find_station(self, name: str) -> Optional[dict[str, Any]]:
        for record in self._stations:
            if record["name"] == name:
                return record
        return None

    # ------------------------------------------------------------------ #
    # Integrity checks
    # ------------------------------------------------------------------ #
    def check_integrity(self) -> IntegrityReport:
        """Validate coverage, connection relationships and distance data."""
        report = IntegrityReport()

        # Station records.
        listed: set[str] = set()
        for record in self._stations:
            name = record.get("name")
            if not name:
                report.errors.append("Station record without a name")
                continue
            if name in listed:
                report.errors.append(f"Duplicate station record: '{name}'")
            listed.add(name)
            if not record.get("lines"):
                report.warnings.append(f"Station '{name}' has no line information")

        # Coverage of main lines and representative stations.
        for line in MAIN_LINES:
            if line not in self.lines:
                report.warnings.append(f"Main line '{line}' has no stations in the dataset")
        for station in REPRESENTATIVE_STATIONS:
            if station not in self.station_to_number:
                report.warnings.append(f"Representative station '{station}' is missing")

        # Connection relationships and distances.
        seen_pairs: set[tuple[frozenset, str]] = set()
        for conn in self._connections:
            src, dst, line = conn.get("source"), conn.get("dest"), conn.get("line")
            label = f"{src} -> {dst} ({line})"
            if src not in listed or dst not in listed:
                report.errors.append(f"Connection {label} references a station not in the station list")
            if src == dst:
                report.errors.append(f"Connection {label} is a self-loop")
            distance = conn.get("distance")
            if not _is_valid_distance(distance):
                report.errors.append(f"Connection {label} has invalid distance {distance!r}")
            elif not (MIN_REASONABLE_DISTANCE_M <= distance <= MAX_REASONABLE_DISTANCE_M):
                report.warnings.append(
                    f"Connection {label} distance {distance} m is outside the expected range"
                )
            key = (frozenset((src, dst)), line)
            if key in seen_pairs:
                report.warnings.append(f"Duplicate connection {label}")
            seen_pairs.add(key)
            for name in (src, dst):
                if line not in self.lines_of(name) and name in self.station_to_number:
                    report.warnings.append(f"Station '{name}' is not recorded as served by '{line}'")

        # Connectivity.
        connected: set[str] = set()
        for conn in self._connections:
            connected.add(conn.get("source"))
            connected.add(conn.get("dest"))
        for name in self.station_names():
            if name not in connected:
                report.warnings.append(f"Station '{name}' has no connections")

        if self.station_to_number:
            start = min(self.station_to_number.values())
            visited = {start}
            queue = deque([start])
            while queue:
                node = queue.popleft()
                for edge in self.graph.adjacent(node):
                    if edge.dest not in visited:
                        visited.add(edge.dest)
                        queue.append(edge.dest)
            unreachable = [
                self.name_of(num) for num in self.graph.nodes() if num not in visited
            ]
            if unreachable:
                preview = ", ".join(unreachable[:5])
                report.errors.append(
                    f"{len(unreachable)} station(s) unreachable from '{self.name_of(start)}': {preview}"
                )
        return report

    # ------------------------------------------------------------------ #
    # Update operations
    # ------------------------------------------------------------------ #
    def add_line(self, line_name: str, station_names: list[str], distances: list[int]) -> None:
        """Add a new line from an ordered list of stations.

        Args:
            line_name: Name of the new line.
            station_names: Ordered station names along the line.
            distances: Distances in meters between consecutive stations.

        Raises:
            ValueError: On duplicate line, bad sequence or invalid distances.
        """
        if not line_name:
            raise ValueError("line name must not be empty")
        if line_name in self.lines:
            raise ValueError(f"line '{line_name}' already exists")
        if len(station_names) < 2:
            raise ValueError("a line needs at least two stations")
        if len(set(station_names)) != len(station_names):
            raise ValueError("station sequence contains duplicates")
        if len(distances) != len(station_names) - 1:
            raise ValueError("one distance is required between consecutive stations")
        for distance in distances:
            if not _is_valid_distance(distance):
                raise ValueError(f"invalid distance {distance!r}")

        for name in station_names:
            record = self._find_station(name)
            if record is None:
                self._stations.append({"name": name, "lines": [line_name]})
            elif line_name not in record.get("lines", []):
                record.setdefault("lines", []).append(line_name)
        for idx, distance in enumerate(distances):
            self._connections.append({
                "source": station_names[idx],
                "dest": station_names[idx + 1],
                "distance": distance,
                "line": line_name,
            })
        self.rebuild()

    def modify_station(self, name: str, new_name: Optional[str] = None,
                       lines: Optional[list[str]] = None) -> None:
        """Rename a station and/or replace its recorded lines.

        Note: the lines reported for a station are the union of the recorded
        lines and the lines of its connections.

        Raises:
            ValueError: If the station does not exist or the new name is taken.
        """
        record = self._find_station(name)
        if record is None:
            raise ValueError(f"station '{name}' does not exist")
        if new_name and new_name != name:
            if new_name in self.station_to_number:
                raise ValueError(f"station '{new_name}' already exists")
            record["name"] = new_name
            for conn in self._connections:
                if conn["source"] == name:
                    conn["source"] = new_name
                if conn["dest"] == name:
                    conn["dest"] = new_name
        if lines is not None:
            if not lines:
                raise ValueError("a station must belong to at least one line")
            record["lines"] = list(dict.fromkeys(lines))
        self.rebuild()

    def update_distance(self, station_a: str, station_b: str, distance: int,
                        line: Optional[str] = None) -> int:
        """Update the distance between two adjacent stations.

        Returns:
            The number of connections updated.

        Raises:
            ValueError: If the distance is invalid or no matching connection exists.
        """
        if not _is_valid_distance(distance):
            raise ValueError(f"invalid distance {distance!r}")
        updated = 0
        for conn in self._connections:
            pair = {conn["source"], conn["dest"]}
            if pair == {station_a, station_b} and (line is None or conn["line"] == line):
                conn["distance"] = distance
                updated += 1
        if updated == 0:
            raise ValueError(f"no connection between '{station_a}' and '{station_b}'")
        self.rebuild()
        return updated

    def to_dict(self) -> dict[str, Any]:
        """Return the current dataset in the on-disk JSON structure."""
        return {
            "stations": copy.deepcopy(self._stations),
            "connections": copy.deepcopy(self._connections),
        }

    def save(self, path: str = DATA_FILE_PATH) -> None:
        """Persist the current dataset to a JSON file."""
        save_subway_data(self.to_dict(), path)
