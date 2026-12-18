"""Data integrity checking and data update operations for the subway dataset."""

import copy
from collections import defaultdict, deque
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Dict, List, Optional, Sequence

from data_loader import DATA_FILE_PATH, save_subway_data
from subway_network import SubwayNetwork

# Representative stations of the main lines used for coverage checks.
REPRESENTATIVE_STATIONS: Dict[str, str] = {
    "Line 1": "Pingguoyuan",
    "Line 2": "Xizhimen",
    "Line 4": "Beijing Zoo",
    "Line 5": "Songjiazhuang",
    "Line 6": "Beihai North",
    "Line 8": "Shichahai",
    "Line 10": "Bagou",
    "Line 13": "Lishuiqiao",
    "Line 15": "Sihui East",
    "Changping Line": "Nanshao",
    "Yizhuang Line": "Yizhuang Railway Station",
    "Fangshan Line": "Yancun East",
}

MIN_REASONABLE_DISTANCE_M = 100
MAX_REASONABLE_DISTANCE_M = 5000


@dataclass
class IntegrityReport:
    """Outcome of a data integrity check."""

    passed: bool
    errors: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    check_result: str = ""
    last_check_time: str = ""

    def to_text(self) -> str:
        """Render the report as human readable text."""
        out = [
            "Data integrity check",
            f"Result: {self.check_result}",
            f"Checked at: {self.last_check_time}",
            f"Errors: {len(self.errors)}",
        ]
        out.extend(f"  [ERROR] {item}" for item in self.errors)
        out.append(f"Warnings: {len(self.warnings)}")
        out.extend(f"  [WARN] {item}" for item in self.warnings)
        return "\n".join(out)


class DataIntegrityChecker:
    """Runs coverage, connection and distance checks on a SubwayNetwork."""

    def __init__(self, representative_stations: Optional[Dict[str, str]] = None) -> None:
        self.representative_stations = dict(representative_stations or REPRESENTATIVE_STATIONS)
        self.check_result = "NOT RUN"
        self.last_check_time = ""

    def check(self, network: SubwayNetwork) -> IntegrityReport:
        """Execute all checks and return a report."""
        errors: List[str] = []
        warnings: List[str] = []
        if network.station_count == 0:
            errors.append("Network contains no stations")
        self._check_coverage(network, errors)
        self._check_connections(network, errors, warnings)
        self._check_distances(network, warnings)

        passed = not errors
        self.check_result = "PASSED" if passed else "FAILED"
        self.last_check_time = datetime.now().isoformat(timespec="seconds")
        return IntegrityReport(
            passed=passed,
            errors=errors,
            warnings=warnings,
            check_result=self.check_result,
            last_check_time=self.last_check_time,
        )

    def _check_coverage(self, network: SubwayNetwork, errors: List[str]) -> None:
        """Verify representative stations of main lines are present."""
        for line, station in self.representative_stations.items():
            if line not in network.lines or not network.lines[line].station_sequence:
                errors.append(f"Main line '{line}' has no stations in the network")
                continue
            if not network.has_station(station):
                errors.append(f"Representative station '{station}' of {line} is missing")
                continue
            if line not in network.lines_of(station):
                errors.append(f"Representative station '{station}' is not listed on {line}")

    def _check_connections(
        self, network: SubwayNetwork, errors: List[str], warnings: List[str]
    ) -> None:
        """Verify connection endpoints, line membership and per-line connectivity."""
        errors.extend(network.invalid_entries)

        seen = set()
        for conn in network.connections:
            src, dst, line = conn["source"], conn["dest"], conn["line"]
            key = (tuple(sorted((src, dst))), line)
            if key in seen:
                warnings.append(f"Duplicate connection {src} - {dst} on {line}")
            seen.add(key)
            for name in (src, dst):
                if line not in network.lines_of(name):
                    warnings.append(f"Station '{name}' is not listed as serving {line}")

        for station in network.station_to_number:
            number = network.station_to_number[station]
            if not network.graph.adjacent_edges(number):
                warnings.append(f"Station '{station}' has no connections")

        for line in network.line_names():
            adjacency: Dict[str, set] = defaultdict(set)
            for conn in network.connections:
                if conn["line"] == line:
                    adjacency[conn["source"]].add(conn["dest"])
                    adjacency[conn["dest"]].add(conn["source"])
            if not adjacency:
                continue
            components = 0
            visited = set()
            for node in adjacency:
                if node in visited:
                    continue
                components += 1
                queue = deque([node])
                visited.add(node)
                while queue:
                    current = queue.popleft()
                    for neighbour in adjacency[current]:
                        if neighbour not in visited:
                            visited.add(neighbour)
                            queue.append(neighbour)
            if components > 1:
                warnings.append(f"Line '{line}' is split into {components} disconnected segments")

    def _check_distances(self, network: SubwayNetwork, warnings: List[str]) -> None:
        """Flag distances outside the plausible range for inter-station spacing."""
        for conn in network.connections:
            distance = conn["distance"]
            if distance < MIN_REASONABLE_DISTANCE_M or distance > MAX_REASONABLE_DISTANCE_M:
                warnings.append(
                    f"Distance {distance:.0f} m between '{conn['source']}' and "
                    f"'{conn['dest']}' is outside {MIN_REASONABLE_DISTANCE_M}-"
                    f"{MAX_REASONABLE_DISTANCE_M} m"
                )


class DataManager:
    """Applies update operations to the raw dataset and keeps the network in sync."""

    def __init__(self, data: Dict[str, Any]) -> None:
        self._data: Dict[str, Any] = copy.deepcopy(data)
        self._data.setdefault("stations", [])
        self._data.setdefault("connections", [])
        self._network = SubwayNetwork(self._data)

    @property
    def network(self) -> SubwayNetwork:
        """The current network built from the dataset."""
        return self._network

    @property
    def data(self) -> Dict[str, Any]:
        """A deep copy of the raw dataset."""
        return copy.deepcopy(self._data)

    def _rebuild(self) -> None:
        self._network = SubwayNetwork(self._data)

    def _find_station_entry(self, name: str) -> Optional[Dict[str, Any]]:
        for entry in self._data["stations"]:
            if isinstance(entry, dict) and entry.get("name") == name:
                return entry
        return None

    @staticmethod
    def _validate_distance(distance: Any) -> float:
        if isinstance(distance, bool) or not isinstance(distance, (int, float)) or distance <= 0:
            raise ValueError("Distance must be a positive number of meters")
        return int(distance) if float(distance).is_integer() else float(distance)

    def add_line(self, line_name: str, station_names: Sequence[str], distances: Sequence[float]) -> None:
        """Add a new line with an ordered list of stations and the distances between neighbours.

        Args:
            line_name: Name of the new line.
            station_names: Ordered station names. Existing stations are reused
                and new stations are created.
            distances: Distances in meters between consecutive stations
                (length must be len(station_names) - 1).

        Raises:
            ValueError: On invalid or conflicting input.
        """
        line_name = " ".join(str(line_name).split())
        if not line_name:
            raise ValueError("Line name cannot be empty")
        if self._network.find_line(line_name) is not None:
            raise ValueError(f"Line '{line_name}' already exists")
        if len(station_names) < 2:
            raise ValueError("A line needs at least two stations")
        if len(distances) != len(station_names) - 1:
            raise ValueError("Number of distances must be one less than number of stations")
        checked_distances = [self._validate_distance(d) for d in distances]

        resolved: List[str] = []
        for raw in station_names:
            official = self._network.standardize_name(raw)
            name = official if official is not None else " ".join(str(raw).split())
            if not name:
                raise ValueError("Station name cannot be empty")
            resolved.append(name)

        for name in resolved:
            entry = self._find_station_entry(name)
            if entry is None:
                self._data["stations"].append({"name": name, "lines": [line_name]})
            elif line_name not in entry.setdefault("lines", []):
                entry["lines"].append(line_name)

        for index, distance in enumerate(checked_distances):
            self._data["connections"].append(
                {
                    "source": resolved[index],
                    "dest": resolved[index + 1],
                    "distance": distance,
                    "line": line_name,
                }
            )
        self._rebuild()

    def update_station(
        self,
        name: str,
        new_name: Optional[str] = None,
        lines: Optional[Sequence[str]] = None,
    ) -> None:
        """Rename a station and/or replace its served lines.

        Raises:
            ValueError: If the station does not exist or the new name is taken.
        """
        official = self._network.standardize_name(name)
        if official is None:
            raise ValueError(f"Station '{name}' does not exist")
        entry = self._find_station_entry(official)
        if entry is None:
            raise ValueError(f"Station '{name}' does not exist")

        if new_name is not None:
            cleaned = " ".join(str(new_name).split())
            if not cleaned:
                raise ValueError("New station name cannot be empty")
            if cleaned != official and self._network.has_station(cleaned):
                raise ValueError(f"Station '{cleaned}' already exists")
            if cleaned != official:
                entry["name"] = cleaned
                for conn in self._data["connections"]:
                    if conn.get("source") == official:
                        conn["source"] = cleaned
                    if conn.get("dest") == official:
                        conn["dest"] = cleaned

        if lines is not None:
            cleaned_lines: List[str] = []
            for line in lines:
                text = str(line).strip()
                if text and text not in cleaned_lines:
                    cleaned_lines.append(text)
            entry["lines"] = cleaned_lines
        self._rebuild()

    def update_distance(self, station_a: str, station_b: str, distance: float) -> None:
        """Update the distance of every connection between two stations.

        Raises:
            ValueError: If the stations are not directly connected or distance is invalid.
        """
        name_a = self._network.standardize_name(station_a)
        name_b = self._network.standardize_name(station_b)
        if name_a is None or name_b is None:
            raise ValueError("Both stations must exist")
        value = self._validate_distance(distance)
        updated = 0
        for conn in self._data["connections"]:
            if {conn.get("source"), conn.get("dest")} == {name_a, name_b}:
                conn["distance"] = value
                updated += 1
        if updated == 0:
            raise ValueError(f"No direct connection between '{name_a}' and '{name_b}'")
        self._rebuild()

    def save(self, path: str = DATA_FILE_PATH) -> None:
        """Persist the current dataset to ``path``."""
        save_subway_data(self._data, path)
