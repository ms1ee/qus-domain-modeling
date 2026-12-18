"""Data management: loading, updating, saving and integrity checking of the network data."""

import json
import os
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence

from data_loader import DATA_FILE_PATH, load_subway_data
from models import SubwayNetwork

MAIN_LINES = (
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

MIN_PLAUSIBLE_DISTANCE_M = 50
MAX_PLAUSIBLE_DISTANCE_M = 10000


@dataclass
class IntegrityReport:
    """Result of a data integrity check."""

    errors: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    checked_stations: int = 0
    checked_connections: int = 0

    @property
    def ok(self) -> bool:
        """True when no errors were found (warnings are allowed)."""
        return not self.errors

    def format_report(self) -> str:
        """Render the report as text."""
        lines = [
            "Data integrity check",
            f"  Stations checked   : {self.checked_stations}",
            f"  Connections checked: {self.checked_connections}",
        ]
        if not self.errors and not self.warnings:
            lines.append("  No problems found.")
        for message in self.errors:
            lines.append(f"  [ERROR] {message}")
        for message in self.warnings:
            lines.append(f"  [WARN]  {message}")
        lines.append("Result: " + ("PASSED" if self.ok else "FAILED"))
        return "\n".join(lines)


def _count_components(network: SubwayNetwork) -> int:
    """Count connected components of the station graph."""
    graph = network.graph
    visited = set()
    components = 0
    for start in graph.nodes():
        if start in visited:
            continue
        components += 1
        stack = [start]
        visited.add(start)
        while stack:
            node = stack.pop()
            for edge in graph.adj(node):
                nxt = edge.other(node)
                if nxt not in visited:
                    visited.add(nxt)
                    stack.append(nxt)
    return components


def check_integrity(network: SubwayNetwork) -> IntegrityReport:
    """Check station coverage, connection integrity and distance accuracy."""
    report = IntegrityReport()
    graph = network.graph
    stations = network.station_names()
    report.checked_stations = len(stations)
    report.checked_connections = graph.edge_count

    for message in network.load_warnings:
        report.errors.append(f"Data load: {message}")

    if not stations:
        report.errors.append("the network contains no stations")

    # Station data coverage: each main line should be represented.
    present_lines = set(network.lines())
    for line in MAIN_LINES:
        if line not in present_lines:
            report.warnings.append(f"main line '{line}' is not covered by any station")

    # Every station should have at least one connection.
    for name in stations:
        if not graph.adj(network.station_number(name)):
            report.warnings.append(f"station '{name}' has no connections")

    # Connection integrity and distance accuracy.
    seen = set()
    for edge in graph.edges():
        src_name = network.station_name(edge.source)
        dst_name = network.station_name(edge.dest)
        for name in (src_name, dst_name):
            if edge.line not in graph.station_lines.get(name, []):
                report.errors.append(f"station '{name}' is not registered on line '{edge.line}'")
        if edge not in graph.adj(edge.source) or edge not in graph.adj(edge.dest):
            report.errors.append(f"connection {src_name} - {dst_name} is not bidirectional")
        key = (min(edge.source, edge.dest), max(edge.source, edge.dest), edge.line)
        if key in seen:
            report.warnings.append(f"duplicate connection {src_name} - {dst_name} on '{edge.line}'")
        seen.add(key)
        if not (MIN_PLAUSIBLE_DISTANCE_M <= edge.distance <= MAX_PLAUSIBLE_DISTANCE_M):
            report.warnings.append(
                f"distance {edge.distance} m between {src_name} and {dst_name} is outside the plausible range"
            )

    components = _count_components(network)
    if components > 1:
        report.warnings.append(f"network has {components} disconnected components")
    return report


class DataManager:
    """Loads and updates the subway network data.

    All updates are applied to the in-memory dataset and the network is rebuilt
    from it; call ``save`` to persist changes to the JSON file.
    """

    def __init__(self, data_source_path: str = DATA_FILE_PATH) -> None:
        self.data_source_path = data_source_path
        self._data: Optional[Dict[str, Any]] = None
        self.network: Optional[SubwayNetwork] = None

    def load(self) -> SubwayNetwork:
        """Load the dataset file and build the network."""
        self._data = load_subway_data(self.data_source_path)
        self.network = SubwayNetwork.from_data(self._data)
        return self.network

    def _ensure_loaded(self) -> None:
        if self._data is None:
            self.load()

    def _rebuild(self) -> None:
        self.network = SubwayNetwork.from_data(self._data)

    def add_line(self, line_name: str, station_names: Sequence[str], distances_meters: Sequence[float]) -> None:
        """Add a new line with its ordered stations and the distances between consecutive stations.

        Raises:
            ValueError: If the input is invalid or the line already exists.
        """
        self._ensure_loaded()
        if not line_name or not line_name.strip():
            raise ValueError("line name cannot be empty")
        line_name = line_name.strip()
        if line_name in self.network.lines():
            raise ValueError(f"line '{line_name}' already exists")
        names = [str(name).strip() for name in station_names]
        if len(names) < 2:
            raise ValueError("a line needs at least two stations")
        if len(set(names)) != len(names):
            raise ValueError("station names on a line must be unique")
        if len(distances_meters) != len(names) - 1:
            raise ValueError("one distance is required between each pair of consecutive stations")
        for distance in distances_meters:
            if isinstance(distance, bool) or not isinstance(distance, (int, float)) or distance <= 0:
                raise ValueError("distances must be positive numbers of meters")

        stations = self._data.setdefault("stations", [])
        connections = self._data.setdefault("connections", [])
        by_name = {entry.get("name"): entry for entry in stations}
        for name in names:
            if name in by_name:
                entry_lines = by_name[name].setdefault("lines", [])
                if line_name not in entry_lines:
                    entry_lines.append(line_name)
            else:
                entry = {"name": name, "lines": [line_name]}
                stations.append(entry)
                by_name[name] = entry
        for index, distance in enumerate(distances_meters):
            connections.append(
                {
                    "source": names[index],
                    "dest": names[index + 1],
                    "distance": int(round(distance)),
                    "line": line_name,
                }
            )
        self._rebuild()

    def modify_station(
        self,
        name: str,
        new_name: Optional[str] = None,
        lines: Optional[Sequence[str]] = None,
    ) -> None:
        """Rename a station and/or replace its line list.

        Raises:
            KeyError: If the station does not exist.
            ValueError: If the new name is taken or the change would orphan a connection.
        """
        self._ensure_loaded()
        stations = self._data.get("stations", [])
        connections = self._data.get("connections", [])
        entry = next((s for s in stations if s.get("name") == name), None)
        if entry is None:
            raise KeyError(f"unknown station '{name}'")

        if new_name is not None and new_name.strip() and new_name.strip() != name:
            target = new_name.strip()
            if any(s.get("name") == target for s in stations):
                raise ValueError(f"station '{target}' already exists")
            entry["name"] = target
            for connection in connections:
                if connection.get("source") == name:
                    connection["source"] = target
                if connection.get("dest") == name:
                    connection["dest"] = target
            name = target

        if lines is not None:
            new_lines = list(dict.fromkeys(line for line in lines if line))
            if not new_lines:
                raise ValueError("a station must belong to at least one line")
            for connection in connections:
                if name in (connection.get("source"), connection.get("dest")):
                    if connection.get("line") not in new_lines:
                        raise ValueError(
                            f"line '{connection.get('line')}' is still used by a connection of '{name}'"
                        )
            entry["lines"] = new_lines
        self._rebuild()

    def update_distance(self, source: str, dest: str, distance_meters: float) -> int:
        """Update the distance between two directly connected stations.

        Returns:
            The number of connection records updated.

        Raises:
            KeyError: If no direct connection exists between the stations.
            ValueError: If the distance is invalid.
        """
        self._ensure_loaded()
        if isinstance(distance_meters, bool) or not isinstance(distance_meters, (int, float)) or distance_meters < 0:
            raise ValueError("distance must be a non-negative number of meters")
        if source == dest:
            raise ValueError("source and destination must differ")
        matched = [
            c
            for c in self._data.get("connections", [])
            if {c.get("source"), c.get("dest")} == {source, dest}
        ]
        if not matched:
            raise KeyError(f"no direct connection between '{source}' and '{dest}'")
        for connection in matched:
            connection["distance"] = int(round(distance_meters))
        self._rebuild()
        return len(matched)

    def save(self, path: Optional[str] = None) -> str:
        """Write the current dataset to a JSON file and return the written path."""
        self._ensure_loaded()
        target = os.path.abspath(path or self.data_source_path)
        with open(target, "w", encoding="utf-8") as handle:
            json.dump(self._data, handle, ensure_ascii=False, indent=2)
        return target

    def check_integrity(self) -> IntegrityReport:
        """Run the data integrity check on the loaded network."""
        self._ensure_loaded()
        return check_integrity(self.network)
