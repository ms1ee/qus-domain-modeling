"""
Subway network data management and integrity checking.

``DataManager`` loads ``subway_data.json``, builds the ``Graph`` used by the
path calculation, standardizes station and line names, and supports in-memory
updates (adding lines, modifying stations, updating distances) and saving.

``DataIntegrityChecker`` validates station coverage, connection integrity and
distance accuracy, and is triggered by the ``--check_data`` CLI argument.
"""

from __future__ import annotations

import re
from collections import deque
from typing import Optional

from data_loader import DATA_FILE_PATH, load_subway_data, save_subway_data
from models import Edge, Graph

MAIN_LINES: tuple[str, ...] = (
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

# Representative stations expected in the dataset (missing ones produce warnings).
REPRESENTATIVE_STATIONS: dict[str, tuple[str, ...]] = {
    "Line 1": ("Pingguoyuan", "Tiananmen East"),
    "Line 2": ("Xizhimen", "Dongzhimen"),
    "Line 5": ("Dongdaqiao",),
}

# Plausible inter-station distance range in meters used for accuracy warnings.
MIN_PLAUSIBLE_DISTANCE_M = 50
MAX_PLAUSIBLE_DISTANCE_M = 10000


def normalize_name(text: str) -> str:
    """Normalize a station or line name for lenient matching (ignores spaces and case)."""
    return re.sub(r"\s+", "", str(text)).lower()


class DataManager:
    """Manages the subway network data and the derived weighted graph.

    Station numbers are assigned as ``S001``, ``S002``, ... in the order the
    stations appear in the data file. Connections referencing unknown stations
    or containing invalid distances are skipped and recorded in
    ``invalid_connections`` so that the integrity checker can report them.
    """

    def __init__(self, data_path: str = DATA_FILE_PATH) -> None:
        self.data_source_path = data_path
        self.version = "1.0"
        self.data: dict = {}
        self.graph = Graph()
        self.station_numbers: dict[str, str] = {}
        self.invalid_connections: list[dict] = []
        self.duplicate_stations: list[str] = []
        self._name_index: dict[str, str] = {}
        self.load()

    # ----- loading and graph construction ----------------------------------
    def load(self) -> None:
        """(Re)load the data file and rebuild the graph."""
        self.data = load_subway_data(self.data_source_path)
        self._rebuild()

    def _rebuild(self) -> None:
        graph = Graph()
        numbers: dict[str, str] = {}
        name_index: dict[str, str] = {}
        self.duplicate_stations = []
        invalid: list[dict] = []

        for idx, entry in enumerate(self.data.get("stations", [])):
            name = str(entry.get("name", "")).strip()
            if not name or name in numbers:
                self.duplicate_stations.append(name)
                continue
            number = f"S{idx + 1:03d}"
            numbers[name] = number
            name_index.setdefault(normalize_name(name), name)
            graph.add_station(number, name)
            graph.set_station_lines(name, list(entry.get("lines", [])))

        for conn in self.data.get("connections", []):
            src = conn.get("source")
            dst = conn.get("dest")
            if src not in numbers or dst not in numbers or src == dst:
                invalid.append(conn)
                continue
            try:
                distance = int(conn["distance"])
            except (KeyError, TypeError, ValueError):
                invalid.append(conn)
                continue
            graph.add_edge(Edge(numbers[src], numbers[dst], distance, conn.get("line", "")))

        self.graph = graph
        self.station_numbers = numbers
        self._name_index = name_index
        self.invalid_connections = invalid

    # ----- queries ----------------------------------------------------------
    def station_names(self) -> list[str]:
        """Sorted list of official station names."""
        return sorted(self.station_numbers.keys())

    def line_names(self) -> list[str]:
        """Sorted list of all line names appearing in the station data."""
        lines: set[str] = set()
        for entry in self.data.get("stations", []):
            lines.update(entry.get("lines", []))
        return sorted(lines)

    def standardize_station_name(self, raw: str) -> Optional[str]:
        """Map user input to the official station name, or None if unknown."""
        if raw is None:
            return None
        return self._name_index.get(normalize_name(raw))

    def canonical_line_name(self, raw: str) -> Optional[str]:
        """Map user input (e.g. '1' or 'line 1') to the official line name, or None."""
        if raw is None:
            return None
        key = normalize_name(raw)
        if key.isdigit():
            key = normalize_name(f"Line {key}")
        for line in self.line_names():
            if normalize_name(line) == key:
                return line
        return None

    def number_for(self, station_name: str) -> str:
        """Return the station number for an official station name."""
        if station_name not in self.station_numbers:
            raise ValueError(f"Unknown station '{station_name}'")
        return self.station_numbers[station_name]

    # ----- updates ----------------------------------------------------------
    def add_line(self, line_name: str, station_names: list[str], distances: list[int]) -> None:
        """Add a new line through the given ordered station names.

        Missing stations are created. ``distances`` must contain one value per
        consecutive pair of stations (in meters).
        """
        line_name = (line_name or "").strip()
        if not line_name:
            raise ValueError("Line name must not be empty")
        if line_name in self.line_names():
            raise ValueError(f"Line '{line_name}' already exists")
        if len(station_names) < 2:
            raise ValueError("A new line needs at least two stations")
        if len(distances) != len(station_names) - 1:
            raise ValueError("Exactly one distance per consecutive station pair is required")
        if any(int(d) <= 0 for d in distances):
            raise ValueError("Distances must be positive")

        stations = self.data.setdefault("stations", [])
        existing = {entry["name"]: entry for entry in stations}
        for name in station_names:
            if name not in existing:
                entry = {"name": name, "lines": []}
                stations.append(entry)
                existing[name] = entry
            if line_name not in existing[name]["lines"]:
                existing[name]["lines"].append(line_name)

        connections = self.data.setdefault("connections", [])
        for i, distance in enumerate(distances):
            connections.append(
                {
                    "source": station_names[i],
                    "dest": station_names[i + 1],
                    "distance": int(distance),
                    "line": line_name,
                }
            )
        self._rebuild()

    def modify_station(self, name: str, new_name: Optional[str] = None,
                       lines: Optional[list[str]] = None) -> None:
        """Rename a station and/or replace its list of lines."""
        stations = self.data.get("stations", [])
        entry = next((s for s in stations if s.get("name") == name), None)
        if entry is None:
            raise ValueError(f"Unknown station '{name}'")
        if new_name and new_name != name:
            if any(s.get("name") == new_name for s in stations):
                raise ValueError(f"Station '{new_name}' already exists")
            entry["name"] = new_name
            for conn in self.data.get("connections", []):
                if conn.get("source") == name:
                    conn["source"] = new_name
                if conn.get("dest") == name:
                    conn["dest"] = new_name
        if lines is not None:
            if not lines:
                raise ValueError("A station must serve at least one line")
            entry["lines"] = list(lines)
        self._rebuild()

    def update_distance(self, station_a: str, station_b: str, distance: int,
                        line: Optional[str] = None) -> None:
        """Update the distance between two directly connected stations."""
        if int(distance) <= 0:
            raise ValueError("Distance must be positive")
        matched = False
        for conn in self.data.get("connections", []):
            pair = {conn.get("source"), conn.get("dest")}
            if pair == {station_a, station_b} and (line is None or conn.get("line") == line):
                conn["distance"] = int(distance)
                matched = True
        if not matched:
            raise ValueError(f"No connection between '{station_a}' and '{station_b}'")
        self._rebuild()

    def save(self, path: Optional[str] = None) -> None:
        """Persist the in-memory data to a JSON file (defaults to the source path)."""
        save_subway_data(self.data, path or self.data_source_path)


class DataIntegrityChecker:
    """Validates coverage, connection integrity and distance accuracy of the data."""

    def __init__(self, manager: DataManager) -> None:
        self.manager = manager
        self.last_check_passed = False
        self.errors: list[str] = []
        self.warnings: list[str] = []

    def run(self) -> bool:
        """Run all checks. Returns True when no errors were found."""
        self.errors = []
        self.warnings = []
        self._check_station_coverage()
        self._check_connections()
        self._check_distances()
        self._check_connectivity()
        self.last_check_passed = not self.errors
        return self.last_check_passed

    def report_lines(self) -> list[str]:
        """Human-readable lines describing the last check."""
        lines = ["Data integrity check:"]
        if not self.errors and not self.warnings:
            lines.append("  No problems found.")
        for message in self.errors:
            lines.append(f"  [ERROR] {message}")
        for message in self.warnings:
            lines.append(f"  [WARN] {message}")
        lines.append("Result: PASSED" if self.last_check_passed else "Result: FAILED")
        return lines

    def _check_station_coverage(self) -> None:
        covered: set[str] = set()
        for entry in self.manager.data.get("stations", []):
            covered.update(entry.get("lines", []))
        for line in MAIN_LINES:
            if line not in covered:
                self.errors.append(f"Main line '{line}' has no stations in the dataset")
        for name in self.manager.duplicate_stations:
            self.errors.append(f"Duplicate or empty station name '{name}'")
        names = set(self.manager.station_names())
        for line, representatives in REPRESENTATIVE_STATIONS.items():
            for station in representatives:
                if station not in names:
                    self.warnings.append(f"Representative station '{station}' of {line} is missing")

    def _check_connections(self) -> None:
        for conn in self.manager.invalid_connections:
            self.errors.append(f"Invalid connection (unknown station, self-loop or bad distance): {conn}")
        seen: set[tuple] = set()
        graph = self.manager.graph
        for conn in self.manager.data.get("connections", []):
            src, dst, line = conn.get("source"), conn.get("dest"), conn.get("line")
            key = (frozenset((src, dst)), line)
            if key in seen:
                self.warnings.append(f"Duplicate connection {src} - {dst} on {line}")
            seen.add(key)
            for endpoint in (src, dst):
                if line not in graph.station_lines.get(endpoint, []):
                    self.warnings.append(f"Station '{endpoint}' does not list line '{line}'")

    def _check_distances(self) -> None:
        for conn in self.manager.data.get("connections", []):
            distance = conn.get("distance")
            if isinstance(distance, bool) or not isinstance(distance, (int, float)) or distance <= 0:
                self.errors.append(f"Connection {conn.get('source')} - {conn.get('dest')} has invalid distance {distance!r}")
            elif distance < MIN_PLAUSIBLE_DISTANCE_M or distance > MAX_PLAUSIBLE_DISTANCE_M:
                self.warnings.append(
                    f"Connection {conn.get('source')} - {conn.get('dest')} has unusual distance {distance} m"
                )

    def _check_connectivity(self) -> None:
        graph: Graph = self.manager.graph
        nodes = graph.nodes()
        for number in nodes:
            if not graph.adjacent(number):
                self.warnings.append(f"Station '{graph.station_name(number)}' has no connections")
        if not nodes:
            self.errors.append("Network contains no stations")
            return
        visited = {nodes[0]}
        queue = deque([nodes[0]])
        while queue:
            current = queue.popleft()
            for edge in graph.adjacent(current):
                nxt = edge.other(current)
                if nxt not in visited:
                    visited.add(nxt)
                    queue.append(nxt)
        for number in nodes:
            if number not in visited:
                self.warnings.append(f"Station '{graph.station_name(number)}' is not connected to the main network")
