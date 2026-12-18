"""Data management: loading, integrity checks and data update operations."""

from __future__ import annotations

import json
from datetime import datetime
from typing import Dict, List, Optional, Sequence, Tuple

from .data_loader import DATA_FILE_PATH, load_subway_data
from .errors import DataUpdateError
from .models import Graph, IntegrityReport
from .subway_network import SubwayNetwork, coerce_distance

#: Main lines that must appear in the dataset.
MAIN_LINES: Tuple[str, ...] = (
    "Line 1", "Line 2", "Line 4", "Line 5", "Line 6", "Line 8", "Line 10",
    "Line 13", "Line 14", "Line 15", "Changping Line", "Yizhuang Line",
    "Fangshan Line", "Airport Line",
)

#: Representative stations expected on some main lines (coverage check).
REPRESENTATIVE_STATIONS: Dict[str, Tuple[str, ...]] = {
    "Line 1": ("Pingguoyuan", "Sihui East"),
    "Line 2": ("Xizhimen", "Dongzhimen"),
    "Line 4": ("Xisi", "Anheqiao North"),
    "Line 5": ("Songjiazhuang",),
    "Line 13": ("Huilongguan",),
}

#: Plausible range for the distance between two adjacent stations (meters).
MIN_SEGMENT_DISTANCE_M = 100.0
MAX_SEGMENT_DISTANCE_M = 8000.0


def _count_components(graph: Graph) -> int:
    """Count connected components of the graph (isolated vertices included)."""
    seen = set()
    components = 0
    for vertex in graph.vertices():
        if vertex in seen:
            continue
        components += 1
        seen.add(vertex)
        stack = [vertex]
        while stack:
            current = stack.pop()
            for edge in graph.adj(current):
                neighbor = edge.other(current)
                if neighbor not in seen:
                    seen.add(neighbor)
                    stack.append(neighbor)
    return components


class DataManager:
    """Owns the subway network and provides integrity checks and updates.

    Attributes:
        data_source: Path the data was loaded from.
        version: Dataset version string (defaults to "1.0").
        network: The ``SubwayNetwork`` holding stations, connections and graph.
    """

    def __init__(self, data_source: str = DATA_FILE_PATH,
                 data: Optional[dict] = None) -> None:
        if data is None:
            data = load_subway_data(data_source)
        self.data_source = data_source
        self.version = str(data.get("version", "1.0"))
        self.network = SubwayNetwork(data)

    @property
    def graph(self) -> Graph:
        """The weighted subway graph."""
        return self.network.graph

    # ------------------------------------------------------------------ #
    # Integrity checks
    # ------------------------------------------------------------------ #
    def check_integrity(self) -> IntegrityReport:
        """Run coverage, connection and distance checks and return the result."""
        errors: List[str] = []
        errors.extend(self._check_coverage())
        errors.extend(self._check_connections())
        errors.extend(self._check_distances())
        return IntegrityReport(passed=not errors, errors=errors,
                               checked_at=datetime.now())

    def _check_coverage(self) -> List[str]:
        """Verify that main lines and representative stations are present."""
        errors: List[str] = []
        present_lines = set(self.network.line_names())
        for line in MAIN_LINES:
            if line not in present_lines:
                errors.append(f"Main line '{line}' has no stations in the dataset")
        for line, stations in REPRESENTATIVE_STATIONS.items():
            for station in stations:
                if not self.network.has_station(station):
                    errors.append(
                        f"Representative station '{station}' of {line} is missing")
        return errors

    def _check_connections(self) -> List[str]:
        """Verify referential integrity and connectivity of the network."""
        errors: List[str] = list(self.network.build_warnings)
        station_lines: Dict[str, List[str]] = {
            rec["name"]: rec["lines"] for rec in self.network.station_records()}

        for name, lines in station_lines.items():
            if not lines:
                errors.append(f"Station '{name}' is not assigned to any line")

        seen_pairs = set()
        for conn in self.network.connection_records():
            source, dest, line = conn["source"], conn["dest"], conn["line"]
            missing = False
            for endpoint in (source, dest):
                if endpoint not in station_lines:
                    errors.append(
                        f"Connection '{source}' - '{dest}' references unknown station '{endpoint}'")
                    missing = True
            if missing:
                continue
            if line not in station_lines[source] or line not in station_lines[dest]:
                errors.append(
                    f"Connection '{source}' - '{dest}' is on line '{line}', but an "
                    f"endpoint does not list that line")
            pair = frozenset((source, dest))
            if pair in seen_pairs:
                errors.append(f"Duplicate connection between '{source}' and '{dest}'")
            seen_pairs.add(pair)

        for name in station_lines:
            if not self.graph.adj(self.network.station_to_number[name]):
                errors.append(f"Station '{name}' has no connections")

        components = _count_components(self.graph)
        if self.graph.vertex_count and components > 1:
            errors.append(
                f"Network is fragmented into {components} disconnected groups of stations")
        return errors

    def _check_distances(self) -> List[str]:
        """Verify that every connection distance is within the plausible range."""
        errors: List[str] = []
        for conn in self.network.connection_records():
            distance = coerce_distance(conn["distance"])
            label = f"'{conn['source']}' - '{conn['dest']}'"
            if distance is None:
                errors.append(f"Distance of connection {label} is invalid: {conn['distance']!r}")
            elif not (MIN_SEGMENT_DISTANCE_M <= distance <= MAX_SEGMENT_DISTANCE_M):
                errors.append(
                    f"Distance of connection {label} ({distance:.0f} m) is outside the "
                    f"plausible range {MIN_SEGMENT_DISTANCE_M:.0f}-{MAX_SEGMENT_DISTANCE_M:.0f} m")
        return errors

    # ------------------------------------------------------------------ #
    # Data updates
    # ------------------------------------------------------------------ #
    def add_line(self, line_name: str, station_names: Sequence[str],
                 distances: Sequence[float]) -> None:
        """Add a new line (see ``SubwayNetwork.add_line``)."""
        self.network.add_line(line_name, station_names, distances)

    def modify_station(self, name: str, new_name: Optional[str] = None,
                       lines: Optional[Sequence[str]] = None) -> None:
        """Rename a station and/or replace its lines."""
        self.network.modify_station(name, new_name=new_name, lines=lines)

    def update_distance(self, a: str, b: str, distance: float) -> None:
        """Update the distance between two adjacent stations."""
        self.network.update_distance(a, b, distance)

    def save(self, path: Optional[str] = None) -> str:
        """Write the current network to a JSON file and return the path.

        Args:
            path: Destination file. Defaults to the file the data was loaded from.

        Raises:
            DataUpdateError: If the file cannot be written.
        """
        target = path or self.data_source
        payload = self.network.to_dict()
        payload["version"] = self.version
        try:
            with open(target, "w", encoding="utf-8") as handle:
                json.dump(payload, handle, ensure_ascii=False, indent=2)
        except OSError as exc:
            raise DataUpdateError(f"Cannot save subway data to {target}: {exc}") from exc
        return target
