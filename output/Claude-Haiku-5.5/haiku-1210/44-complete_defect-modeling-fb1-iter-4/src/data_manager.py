"""Data management: integrity checks and update operations on the subway dataset."""

from __future__ import annotations

import copy
import json
import re
from collections import deque
from dataclasses import dataclass, field
from typing import Any, Dict, Iterable, List, Optional

from src.data_loader import DATA_FILE_PATH, Network, build_network, load_subway_data

# Main lines that must be represented in the dataset (coverage check).
REQUIRED_LINES = (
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
# Plausible range for the distance between adjacent stations (meters).
MIN_PLAUSIBLE_DISTANCE_M = 100
MAX_PLAUSIBLE_DISTANCE_M = 8000


def _normalize_line(name: str) -> str:
    return re.sub(r"\s+", "", str(name)).lower()


@dataclass
class IntegrityReport:
    """Outcome of a data integrity check."""

    errors: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)

    @property
    def passed(self) -> bool:
        """True when no errors were found (warnings are allowed)."""
        return not self.errors

    def to_text(self) -> str:
        """Render the report for the console."""
        lines = ["Data integrity check:"]
        lines.append(f"  Errors: {len(self.errors)}")
        for item in self.errors:
            lines.append(f"    [ERROR] {item}")
        lines.append(f"  Warnings: {len(self.warnings)}")
        for item in self.warnings:
            lines.append(f"    [WARN] {item}")
        lines.append("  Result: " + ("PASSED" if self.passed else "FAILED"))
        return "\n".join(lines)


class DataManager:
    """Loads the subway dataset, checks its integrity and applies updates."""

    def __init__(self, source_file: str = DATA_FILE_PATH) -> None:
        self.source_file = source_file
        self.data: Optional[Dict[str, Any]] = None
        self.network: Optional[Network] = None
        self.last_check_passed = False

    # ------------------------------------------------------------------ loading
    def load(self) -> Network:
        """Load the dataset from the source file and build the network."""
        self.data = load_subway_data(self.source_file)
        self.network = build_network(self.data)
        return self.network

    def _ensure_loaded(self) -> None:
        if self.data is None or self.network is None:
            self.load()

    def _rebuild(self) -> None:
        self.network = build_network(self.data)

    def station_names(self) -> List[str]:
        """Sorted list of all station names."""
        self._ensure_loaded()
        return sorted(self.network.name_to_number)

    def line_names(self) -> List[str]:
        """Sorted list of all line names referenced by stations or connections."""
        self._ensure_loaded()
        names = set()
        for station in self.data["stations"]:
            names.update(str(line) for line in station.get("lines", []))
        for connection in self.data["connections"]:
            names.add(str(connection["line"]))
        return sorted(names)

    def _find_station(self, name: str) -> Optional[Dict[str, Any]]:
        for station in self.data["stations"]:
            if station["name"].strip() == name:
                return station
        return None

    # --------------------------------------------------------- integrity check
    def check_integrity(self) -> IntegrityReport:
        """Run coverage, connection and distance checks on the dataset."""
        self._ensure_loaded()
        report = IntegrityReport()
        stations = self.data["stations"]
        connections = self.data["connections"]
        station_map = {station["name"].strip(): station for station in stations}
        names = set(station_map)

        # 1. Coverage: required main lines must be present with at least two stations.
        lines_present: Dict[str, set] = {}
        for station in stations:
            for line in station.get("lines", []):
                lines_present.setdefault(_normalize_line(line), set()).add(station["name"].strip())
        for connection in connections:
            key = _normalize_line(connection["line"])
            lines_present.setdefault(key, set()).update(
                [str(connection["source"]).strip(), str(connection["dest"]).strip()]
            )
        for required in REQUIRED_LINES:
            members = lines_present.get(_normalize_line(required))
            if not members:
                report.errors.append(f"required line '{required}' is missing from the network data")
            elif len(members) < 2:
                report.errors.append(f"required line '{required}' has fewer than two stations")

        # 2. Connection integrity.
        seen_pairs = set()
        for index, connection in enumerate(connections):
            missing = [k for k in ("source", "dest", "distance", "line") if k not in connection]
            if missing:
                report.errors.append(f"connection #{index} is missing fields: {', '.join(missing)}")
                continue
            src = str(connection["source"]).strip()
            dst = str(connection["dest"]).strip()
            line = str(connection["line"])
            if src not in names:
                report.errors.append(f"connection #{index} references unknown station '{src}'")
            if dst not in names:
                report.errors.append(f"connection #{index} references unknown station '{dst}'")
            if src == dst:
                report.errors.append(f"connection #{index} connects station '{src}' to itself")
                continue
            key = (frozenset((src, dst)), line)
            if key in seen_pairs:
                report.warnings.append(f"duplicate connection {src} - {dst} on '{line}'")
            seen_pairs.add(key)
            for endpoint in (src, dst):
                if endpoint in station_map and line not in station_map[endpoint].get("lines", []):
                    report.warnings.append(
                        f"station '{endpoint}' is not listed as serving line '{line}'"
                    )

        connected = set()
        for connection in connections:
            connected.add(str(connection.get("source", "")).strip())
            connected.add(str(connection.get("dest", "")).strip())
        for name in sorted(names - connected):
            report.errors.append(f"station '{name}' has no connections")
        for station in stations:
            if not station.get("lines"):
                report.warnings.append(f"station '{station['name']}' has no line information")

        # Graph connectivity.
        if self.network is not None and self.network.graph.station_count > 0:
            graph = self.network.graph
            nodes = graph.nodes()
            seen = {nodes[0]}
            queue = deque([nodes[0]])
            while queue:
                node = queue.popleft()
                for edge in graph.adjacent_edges(node):
                    other = edge.other_end(node)
                    if other not in seen:
                        seen.add(other)
                        queue.append(other)
            if len(seen) != len(nodes):
                unreachable = len(nodes) - len(seen)
                report.errors.append(
                    f"network is disconnected: {unreachable} station(s) unreachable from "
                    f"'{self.network.number_to_name[nodes[0]]}'"
                )

        # 3. Distance accuracy.
        for index, connection in enumerate(connections):
            distance = connection.get("distance")
            label = f"connection #{index} ({connection.get('source')} - {connection.get('dest')})"
            if isinstance(distance, bool) or not isinstance(distance, (int, float)):
                report.errors.append(f"{label} has a non-numeric distance")
                continue
            if distance <= 0:
                report.errors.append(f"{label} has a non-positive distance {distance}")
            elif not MIN_PLAUSIBLE_DISTANCE_M <= distance <= MAX_PLAUSIBLE_DISTANCE_M:
                report.warnings.append(
                    f"{label} distance {distance} m is outside the plausible range "
                    f"{MIN_PLAUSIBLE_DISTANCE_M}-{MAX_PLAUSIBLE_DISTANCE_M} m"
                )

        self.last_check_passed = report.passed
        return report

    # ---------------------------------------------------------------- updates
    def add_line(self, line_name: str, station_names: Iterable[str], distances: Iterable[int]) -> None:
        """Add a new line with an ordered station sequence and distances between neighbours."""
        self._ensure_loaded()
        line_name = line_name.strip()
        if not line_name:
            raise ValueError("line name cannot be empty")
        if line_name in self.line_names():
            raise ValueError(f"line '{line_name}' already exists")
        stations = [name.strip() for name in station_names]
        distance_list = list(distances)
        if len(stations) < 2:
            raise ValueError("a line needs at least two stations")
        if len(set(stations)) != len(stations):
            raise ValueError("a line cannot repeat a station")
        if len(distance_list) != len(stations) - 1:
            raise ValueError("number of distances must be one less than number of stations")
        for distance in distance_list:
            if isinstance(distance, bool) or not isinstance(distance, int) or distance <= 0:
                raise ValueError("distances must be positive integers (meters)")

        for name in stations:
            station = self._find_station(name)
            if station is None:
                self.data["stations"].append({"name": name, "lines": [line_name]})
            elif line_name not in station.setdefault("lines", []):
                station["lines"].append(line_name)
        for index, distance in enumerate(distance_list):
            self.data["connections"].append(
                {
                    "source": stations[index],
                    "dest": stations[index + 1],
                    "distance": distance,
                    "line": line_name,
                }
            )
        self._rebuild()

    def modify_station(
        self,
        old_name: str,
        new_name: Optional[str] = None,
        add_lines: Iterable[str] = (),
        remove_lines: Iterable[str] = (),
    ) -> None:
        """Rename a station and/or change the lines it serves."""
        self._ensure_loaded()
        station = self._find_station(old_name.strip())
        if station is None:
            raise ValueError(f"station '{old_name}' does not exist")
        old = station["name"].strip()
        if new_name is not None and new_name.strip() and new_name.strip() != old:
            target = new_name.strip()
            if self._find_station(target) is not None:
                raise ValueError(f"station '{target}' already exists")
            station["name"] = target
            for connection in self.data["connections"]:
                if str(connection["source"]).strip() == old:
                    connection["source"] = target
                if str(connection["dest"]).strip() == old:
                    connection["dest"] = target
        lines = station.setdefault("lines", [])
        for line in add_lines:
            if line not in lines:
                lines.append(line)
        for line in remove_lines:
            if line in lines:
                lines.remove(line)
        self._rebuild()

    def update_distance(self, station_a: str, station_b: str, distance: int, line: Optional[str] = None) -> int:
        """Update the distance between two adjacent stations. Returns the number of updated connections."""
        self._ensure_loaded()
        if isinstance(distance, bool) or not isinstance(distance, int) or distance <= 0:
            raise ValueError("distance must be a positive integer (meters)")
        a, b = station_a.strip(), station_b.strip()
        updated = 0
        for connection in self.data["connections"]:
            src, dst = str(connection["source"]).strip(), str(connection["dest"]).strip()
            pair = {src, dst} == {a, b}
            if pair and (line is None or connection["line"] == line):
                connection["distance"] = distance
                updated += 1
        if updated == 0:
            raise ValueError(f"no connection found between '{a}' and '{b}'")
        self._rebuild()
        return updated

    def save(self, path: Optional[str] = None) -> str:
        """Write the current dataset to a JSON file and return the path used."""
        self._ensure_loaded()
        target = path or self.source_file
        with open(target, "w", encoding="utf-8") as fh:
            json.dump(copy.deepcopy(self.data), fh, ensure_ascii=False, indent=2)
        return target
