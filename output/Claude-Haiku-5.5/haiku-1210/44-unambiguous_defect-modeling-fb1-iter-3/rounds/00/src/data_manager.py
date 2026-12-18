"""Data management: integrity checks and data update operations.

Updates modify the raw dataset and rebuild the network so that the graph,
the station numbering and the name indexes always stay consistent with the data.
"""

import copy
import json
import os
from collections import deque
from dataclasses import dataclass, field
from typing import Dict, List, Optional

from data_loader import DATA_FILE_PATH, load_subway_data
from subway_network import SubwayNetwork

EXPECTED_MAIN_LINES = (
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

# Distances outside this range between adjacent stations are reported as suspicious.
MIN_PLAUSIBLE_DISTANCE_M = 200
MAX_PLAUSIBLE_DISTANCE_M = 10000


@dataclass
class IntegrityReport:
    """Result of a data integrity check.

    Attributes:
        errors: problems that make the data unusable for routing.
        warnings: suspicious or incomplete data that does not block routing.
        statistics: summary counts of the dataset.
    """

    errors: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    statistics: Dict[str, int] = field(default_factory=dict)

    @property
    def passed(self) -> bool:
        """True if no errors were found."""
        return not self.errors

    def render(self) -> str:
        """Return a human-readable text summary of the report."""
        lines = ["Data integrity check", "-" * 60]
        for key, value in self.statistics.items():
            lines.append(f"{key}: {value}")
        for message in self.errors:
            lines.append(f"[ERROR] {message}")
        for message in self.warnings:
            lines.append(f"[WARN]  {message}")
        if not self.errors and not self.warnings:
            lines.append("No problems found.")
        lines.append("-" * 60)
        lines.append("Result: PASSED" if self.passed else "Result: FAILED")
        return "\n".join(lines)


class DataManager:
    """Loads the subway dataset, checks its integrity and applies updates."""

    def __init__(self, data_source_path: str = DATA_FILE_PATH) -> None:
        self.data_source_path = data_source_path
        self.raw: dict = load_subway_data(data_source_path)
        self.raw.setdefault("stations", [])
        self.raw.setdefault("connections", [])
        self.network = SubwayNetwork(self.raw)
        self.last_check_passed = False

    def _rebuild(self) -> None:
        self.network = SubwayNetwork(self.raw)
        self.last_check_passed = False

    # ------------------------------------------------------------ integrity
    def check_integrity(self) -> IntegrityReport:
        """Run coverage, connection and distance checks on the dataset."""
        report = IntegrityReport()
        stations = self.raw.get("stations", [])
        connections = self.raw.get("connections", [])
        if not isinstance(stations, list):
            report.errors.append("'stations' must be a list")
            stations = []
        if not isinstance(connections, list):
            report.errors.append("'connections' must be a list")
            connections = []

        # --- station data
        station_names: List[str] = []
        station_lines: Dict[str, List[str]] = {}
        for idx, entry in enumerate(stations):
            if not isinstance(entry, dict):
                report.errors.append(f"station #{idx} is not an object")
                continue
            name = entry.get("name")
            if not isinstance(name, str) or not name.strip():
                report.errors.append(f"station #{idx} has no valid name")
                continue
            name = name.strip()
            lines = entry.get("lines")
            if not isinstance(lines, list) or not lines:
                report.warnings.append(f"station '{name}' has no line information")
                lines = []
            station_names.append(name)
            station_lines[name] = [str(line).strip() for line in lines]

        duplicates = sorted({n for n in station_names if station_names.count(n) > 1})
        for name in duplicates:
            report.errors.append(f"duplicate station name '{name}'")
        name_set = set(station_names)

        # --- connection data
        connected: set = set()
        seen_keys: set = set()
        lines_in_data: set = set()
        for lines in station_lines.values():
            lines_in_data.update(lines)

        for idx, conn in enumerate(connections):
            if not isinstance(conn, dict):
                report.errors.append(f"connection #{idx} is not an object")
                continue
            missing = [k for k in ("source", "dest", "distance", "line") if k not in conn]
            if missing:
                report.errors.append(f"connection #{idx} is missing fields: {', '.join(missing)}")
                continue
            src, dst, line, distance = conn["source"], conn["dest"], conn["line"], conn["distance"]
            if not all(isinstance(v, str) for v in (src, dst, line)):
                report.errors.append(f"connection #{idx} has non-string station or line names")
                continue
            label = f"connection {src} - {dst} ({line})"
            lines_in_data.add(line)

            if isinstance(distance, bool) or not isinstance(distance, (int, float)):
                report.errors.append(f"{label}: distance must be a number of meters")
                continue
            if distance <= 0:
                report.errors.append(f"{label}: distance must be positive")
            elif not MIN_PLAUSIBLE_DISTANCE_M <= distance <= MAX_PLAUSIBLE_DISTANCE_M:
                report.warnings.append(f"{label}: distance {distance} m is outside the plausible range")

            if src == dst:
                report.errors.append(f"{label}: a station cannot connect to itself")
                continue
            missing_endpoints = [e for e in (src, dst) if e not in name_set]
            for endpoint in missing_endpoints:
                report.errors.append(f"{label}: station '{endpoint}' is not defined")
            if missing_endpoints:
                continue

            key = (min(src, dst), max(src, dst), line)
            if key in seen_keys:
                report.errors.append(f"{label}: duplicate connection")
                continue
            seen_keys.add(key)
            connected.update((src, dst))

            for endpoint in (src, dst):
                if line not in station_lines.get(endpoint, []):
                    report.warnings.append(
                        f"{label}: station '{endpoint}' does not list line '{line}'"
                    )

        # --- coverage of main lines
        for line in EXPECTED_MAIN_LINES:
            if line not in lines_in_data:
                report.warnings.append(f"main line '{line}' is not covered by the dataset")

        for name in sorted(name_set - connected):
            report.warnings.append(f"station '{name}' has no connections")

        for message in self.network.skipped_connections:
            report.warnings.append(f"skipped during network build: {message}")

        # --- connectivity
        components = self._count_components()
        if components > 1:
            report.warnings.append(f"network is split into {components} disconnected components")

        report.statistics = {
            "stations": len(station_names),
            "connections": len(connections),
            "lines": len(lines_in_data),
            "graph nodes": self.network.graph.node_count,
            "graph edges": self.network.graph.edge_count,
        }
        self.last_check_passed = report.passed
        return report

    def _count_components(self) -> int:
        graph = self.network.graph
        visited = set()
        components = 0
        for start in graph.nodes():
            if start in visited:
                continue
            components += 1
            queue = deque([start])
            visited.add(start)
            while queue:
                node = queue.popleft()
                for edge in graph.neighbors(node):
                    if edge.dest not in visited:
                        visited.add(edge.dest)
                        queue.append(edge.dest)
        return components

    # ------------------------------------------------------------ updates
    def _official_station(self, name: str) -> str:
        official = self.network.resolve_station(name)
        if official is None:
            raise ValueError(f"Station '{name}' does not exist")
        return official

    @staticmethod
    def _validate_distance(distance) -> int:
        if isinstance(distance, bool) or not isinstance(distance, int) or distance <= 0:
            raise ValueError("Distance must be a positive integer number of meters")
        return distance

    def add_line(self, line_name: str, station_names: List[str], distances: List[int]) -> None:
        """Add a new line as a chain of stations.

        Args:
            line_name: name of the new line; must not already exist.
            station_names: ordered station names of the line (at least two).
            distances: distances in meters between consecutive stations.

        Raises:
            ValueError: if the input is invalid.
        """
        line_name = str(line_name).strip()
        if not line_name:
            raise ValueError("Line name cannot be empty")
        if self.network.resolve_line(line_name) is not None:
            raise ValueError(f"Line '{line_name}' already exists")
        names = [str(n).strip() for n in station_names]
        if len(names) < 2:
            raise ValueError("A line needs at least two stations")
        if len(set(names)) != len(names):
            raise ValueError("Station names on a new line must be unique")
        if len(distances) != len(names) - 1:
            raise ValueError("Exactly one distance per adjacent station pair is required")
        for distance in distances:
            self._validate_distance(distance)

        stations = self.raw["stations"]
        index = {entry.get("name"): entry for entry in stations if isinstance(entry, dict)}
        for name in names:
            if name in index:
                lines = index[name].setdefault("lines", [])
                if line_name not in lines:
                    lines.append(line_name)
            else:
                entry = {"name": name, "lines": [line_name]}
                stations.append(entry)
                index[name] = entry

        for i, distance in enumerate(distances):
            self.raw["connections"].append(
                {"source": names[i], "dest": names[i + 1], "distance": distance, "line": line_name}
            )
        self._rebuild()

    def update_station(self, name: str, lines: Optional[List[str]] = None,
                       new_name: Optional[str] = None) -> None:
        """Modify the line membership and/or the name of an existing station."""
        official = self._official_station(name)
        entry = next(
            (e for e in self.raw["stations"] if isinstance(e, dict) and e.get("name") == official),
            None,
        )
        if entry is None:
            raise ValueError(f"Station '{official}' is not in the station data")
        if lines is not None:
            cleaned = []
            for line in lines:
                text = str(line).strip()
                if text and text not in cleaned:
                    cleaned.append(text)
            if not cleaned:
                raise ValueError("A station must be served by at least one line")
            entry["lines"] = cleaned
        if new_name is not None:
            target = str(new_name).strip()
            if not target:
                raise ValueError("New station name cannot be empty")
            if target != official and self.network.has_station(target):
                raise ValueError(f"Station '{target}' already exists")
            entry["name"] = target
            for conn in self.raw["connections"]:
                if isinstance(conn, dict):
                    if conn.get("source") == official:
                        conn["source"] = target
                    if conn.get("dest") == official:
                        conn["dest"] = target
        self._rebuild()

    def update_distance(self, station_a: str, station_b: str, distance: int,
                        line: Optional[str] = None) -> None:
        """Update the distance between two adjacent stations.

        Args:
            station_a: first station name.
            station_b: second station name.
            distance: new distance in meters (positive integer).
            line: optional line name to restrict the update to one connection.

        Raises:
            ValueError: if the stations are not directly connected.
        """
        self._validate_distance(distance)
        a = self._official_station(station_a)
        b = self._official_station(station_b)
        matches = [
            conn for conn in self.raw["connections"]
            if isinstance(conn, dict)
            and {conn.get("source"), conn.get("dest")} == {a, b}
            and (line is None or conn.get("line") == line)
        ]
        if not matches:
            raise ValueError(f"No connection between '{a}' and '{b}'")
        for conn in matches:
            conn["distance"] = distance
        self._rebuild()

    # ------------------------------------------------------------ persistence
    def save(self, path: Optional[str] = None) -> str:
        """Write the current dataset to a JSON file and return the path written."""
        target = path or self.data_source_path
        directory = os.path.dirname(os.path.abspath(target))
        os.makedirs(directory, exist_ok=True)
        temp_path = target + ".tmp"
        with open(temp_path, "w", encoding="utf-8") as handle:
            json.dump(copy.deepcopy(self.raw), handle, ensure_ascii=False, indent=2)
        os.replace(temp_path, target)
        return target
