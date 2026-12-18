"""Data integrity checking and data update operations.

:func:`check_integrity` validates the raw dataset and the built network.
:class:`DataManager` supports adding lines, modifying stations, updating
distances and saving the data back to the JSON file.
"""

from __future__ import annotations

import json
from collections import deque
from typing import Any, Dict, Iterable, List, Optional, Set

try:  # when imported as part of the ``src`` package
    from .data_loader import DATA_FILE_PATH, load_subway_data
    from .models import SubwayNetwork
except ImportError:  # when the src/ directory itself is on sys.path
    from data_loader import DATA_FILE_PATH, load_subway_data
    from models import SubwayNetwork

MAIN_LINES: List[str] = [
    "Line 1", "Line 2", "Line 4", "Line 5", "Line 6", "Line 8", "Line 10",
    "Line 13", "Line 14", "Line 15", "Changping Line", "Yizhuang Line",
    "Fangshan Line", "Airport Line",
]
MIN_PLAUSIBLE_DISTANCE_M: int = 100
MAX_PLAUSIBLE_DISTANCE_M: int = 10000
REQUIRED_CONNECTION_KEYS = ("source", "dest", "distance", "line")


class IntegrityReport:
    """Collects errors, warnings and informational messages."""

    def __init__(self) -> None:
        self.errors: List[str] = []
        self.warnings: List[str] = []
        self.info: List[str] = []

    def error(self, message: str) -> None:
        self.errors.append(message)

    def warn(self, message: str) -> None:
        self.warnings.append(message)

    @property
    def ok(self) -> bool:
        """True when there are no errors (warnings are allowed)."""
        return not self.errors

    def render(self) -> str:
        """Return a human-readable summary of the report."""
        lines = ["Data integrity check"]
        lines.extend(f"  INFO: {m}" for m in self.info)
        lines.extend(f"  WARNING: {m}" for m in self.warnings)
        lines.extend(f"  ERROR: {m}" for m in self.errors)
        status = "PASSED" if self.ok else "FAILED"
        lines.append(f"Result: {status} "
                     f"({len(self.errors)} error(s), {len(self.warnings)} warning(s))")
        return "\n".join(lines)


def _count_components(network: SubwayNetwork) -> int:
    """Count connected components of the network graph."""
    seen: Set[int] = set()
    count = 0
    for vertex in network.graph.vertices():
        if vertex in seen:
            continue
        count += 1
        seen.add(vertex)
        queue = deque([vertex])
        while queue:
            node = queue.popleft()
            for edge in network.graph.adj(node):
                other = edge.other(node)
                if other not in seen:
                    seen.add(other)
                    queue.append(other)
    return count


def check_integrity(data: Any) -> IntegrityReport:
    """Run data integrity checks on the subway dataset.

    Checks performed:
        * Structure and naming of stations and connections.
        * Connection references (both endpoints must be known stations).
        * Distance accuracy (positive integers within a plausible range).
        * Bidirectional/duplicate connection detection.
        * Line coverage for the main lines.
        * Isolated stations and graph connectivity.
    """
    report = IntegrityReport()
    if (not isinstance(data, dict)
            or not isinstance(data.get("stations"), list)
            or not isinstance(data.get("connections"), list)):
        report.error("data must contain 'stations' and 'connections' lists")
        return report

    names: Set[str] = set()
    station_lines: Dict[str, Set[str]] = {}
    for idx, station in enumerate(data["stations"]):
        if (not isinstance(station, dict)
                or not isinstance(station.get("name"), str)
                or not station["name"].strip()):
            report.error(f"station entry #{idx} has no valid name")
            continue
        name = station["name"]
        if name in names:
            report.warn(f"duplicate station entry '{name}'")
        names.add(name)
        lines = station.get("lines")
        if not isinstance(lines, list) or not lines:
            report.warn(f"station '{name}' has no line affiliation")
            lines = []
        station_lines.setdefault(name, set()).update(
            x for x in lines if isinstance(x, str))

    seen_pairs: Set[frozenset] = set()
    for idx, conn in enumerate(data["connections"]):
        if (not isinstance(conn, dict)
                or any(key not in conn for key in REQUIRED_CONNECTION_KEYS)):
            report.error(f"connection entry #{idx} is malformed")
            continue
        src, dst = conn["source"], conn["dest"]
        dist, line = conn["distance"], conn["line"]
        label = f"'{src}' - '{dst}' ({line})"

        for endpoint in (src, dst):
            if endpoint not in names:
                report.error(f"connection {label} references unknown station '{endpoint}'")
        if src == dst:
            report.error(f"connection {label} links a station to itself")

        if not isinstance(dist, int) or isinstance(dist, bool) or dist <= 0:
            report.error(f"connection {label} has invalid distance {dist!r}")
        elif not MIN_PLAUSIBLE_DISTANCE_M <= dist <= MAX_PLAUSIBLE_DISTANCE_M:
            report.warn(f"connection {label} distance {dist} m is outside the "
                        f"plausible range")

        pair = frozenset((src, dst))
        if pair in seen_pairs:
            report.warn(f"duplicate connection {label}")
        seen_pairs.add(pair)

        for endpoint in (src, dst):
            if endpoint in station_lines and line not in station_lines[endpoint]:
                report.warn(f"line '{line}' is not listed for station '{endpoint}'")

    try:
        network = SubwayNetwork.from_data(data)
    except (KeyError, TypeError, ValueError) as exc:
        report.error(f"network could not be built: {exc}")
        return report

    report.info.append(f"{network.num_stations()} stations, "
                       f"{network.graph.num_edges()} connections, "
                       f"{len(network.line_names())} lines")
    if network.num_stations() == 0:
        report.error("no stations in the network")

    for line in MAIN_LINES:
        count = len(network.stations_on_line(line))
        if count == 0:
            report.error(f"main line '{line}' is not covered by the station data")
        elif count < 2:
            report.warn(f"main line '{line}' has only {count} station(s)")

    for name in network.station_names():
        if not network.graph.adj(network.number_of(name)):
            report.warn(f"station '{name}' has no connections")

    components = _count_components(network)
    if components > 1:
        report.warn(f"network is split into {components} disconnected components")
    return report


class DataManager:
    """Mutable wrapper around the raw subway dataset with update operations."""

    def __init__(self, data: Dict[str, Any], path: str = DATA_FILE_PATH) -> None:
        self.data = data
        self.path = path

    @classmethod
    def from_file(cls, path: str = DATA_FILE_PATH) -> "DataManager":
        """Create a manager from a JSON file."""
        return cls(load_subway_data(path), path)

    def network(self) -> SubwayNetwork:
        """Build a fresh network model from the current data."""
        return SubwayNetwork.from_data(self.data)

    def _find_station(self, name: str) -> Optional[Dict[str, Any]]:
        for station in self.data["stations"]:
            if station.get("name") == name:
                return station
        return None

    def _connections_between(self, name_a: str, name_b: str) -> List[Dict[str, Any]]:
        pair = frozenset((name_a, name_b))
        return [c for c in self.data["connections"]
                if frozenset((c.get("source"), c.get("dest"))) == pair]

    def add_line(self, line_name: str, station_names: List[str],
                 distances: Iterable[int]) -> None:
        """Add a new line described by an ordered station list.

        Args:
            line_name: Name of the new line.
            station_names: Ordered station names of the line.
            distances: Distances in meters between consecutive stations.

        Raises:
            ValueError: If the input is inconsistent or the line exists.
        """
        line_name = line_name.strip()
        if not line_name:
            raise ValueError("line name must not be empty")
        if line_name in self.network().line_names():
            raise ValueError(f"line '{line_name}' already exists")
        if len(station_names) < 2:
            raise ValueError("a line needs at least two stations")
        if len(set(station_names)) != len(station_names):
            raise ValueError("station list contains duplicates")
        distances = list(distances)
        if len(distances) != len(station_names) - 1:
            raise ValueError("expected one distance per consecutive station pair")
        if any(not isinstance(d, int) or d <= 0 for d in distances):
            raise ValueError("distances must be positive integers")

        for name in station_names:
            station = self._find_station(name)
            if station is None:
                self.data["stations"].append({"name": name, "lines": [line_name]})
            elif line_name not in station.setdefault("lines", []):
                station["lines"].append(line_name)

        for i, dist in enumerate(distances):
            self.data["connections"].append({
                "source": station_names[i],
                "dest": station_names[i + 1],
                "distance": dist,
                "line": line_name,
            })

    def modify_station(self, old_name: str, new_name: Optional[str] = None,
                       lines: Optional[List[str]] = None) -> None:
        """Rename a station and/or replace its line affiliations.

        Raises:
            KeyError: If the station does not exist.
            ValueError: If the new name is already used.
        """
        station = self._find_station(old_name)
        if station is None:
            raise KeyError(f"unknown station '{old_name}'")
        if new_name and new_name != old_name:
            if self._find_station(new_name) is not None:
                raise ValueError(f"station '{new_name}' already exists")
            station["name"] = new_name
            for conn in self.data["connections"]:
                if conn.get("source") == old_name:
                    conn["source"] = new_name
                if conn.get("dest") == old_name:
                    conn["dest"] = new_name
        if lines is not None:
            station["lines"] = list(lines)

    def update_distance(self, name_a: str, name_b: str, distance: int) -> None:
        """Update the distance of the connection between two stations.

        Raises:
            ValueError: If the distance is not positive.
            KeyError: If no such connection exists.
        """
        if not isinstance(distance, int) or distance <= 0:
            raise ValueError("distance must be a positive integer")
        matches = self._connections_between(name_a, name_b)
        if not matches:
            raise KeyError(f"no connection between '{name_a}' and '{name_b}'")
        for conn in matches:
            conn["distance"] = distance

    def save(self, path: Optional[str] = None) -> None:
        """Write the current data to a JSON file (UTF-8)."""
        target = path or self.path
        with open(target, "w", encoding="utf-8") as handle:
            json.dump(self.data, handle, ensure_ascii=False, indent=2)
