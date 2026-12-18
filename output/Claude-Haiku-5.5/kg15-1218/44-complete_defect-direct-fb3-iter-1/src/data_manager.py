"""Data management for the Beijing Subway network.

``SubwayNetwork`` loads station, line and connection data, assigns integer
station numbers, builds the weighted ``Graph``, supports data updates
(adding lines, modifying stations, updating distances) and integrity checks.
"""

import re
from collections import deque
from typing import Any, Dict, List, Optional, Set, Tuple

from data_loader import load_subway_data
from models import Edge, Graph

# Representative stations for main lines, used by the coverage check.
MAIN_LINE_REPRESENTATIVES: Dict[str, List[str]] = {
    "Line 1": ["苹果园", "四惠东"],
    "Line 2": ["西直门", "东直门"],
    "Line 4": ["安河桥北", "北宫门"],
    "Line 5": ["天通苑北", "宋家庄"],
    "Line 6": ["海淀五路居", "北海北"],
    "Line 8": ["朱辛庄", "鼓楼大街"],
    "Line 10": ["巴沟", "西局"],
    "Line 13": ["回龙观", "霍营"],
    "Line 14": ["张郭庄", "北京南站"],
    "Line 15": ["俸伯", "望京西"],
}

# Plausible physical distance range between adjacent stations (meters).
MIN_PLAUSIBLE_DISTANCE_M = 100
MAX_PLAUSIBLE_DISTANCE_M = 10000


class DataError(Exception):
    """Raised for invalid data or invalid data update requests."""


def normalize_key(name: str) -> str:
    """Normalize a station or line name for lookup.

    Removes whitespace, ignores case and drops a trailing "站" (station) suffix.
    """
    key = re.sub(r"\s+", "", str(name)).casefold()
    if len(key) > 1 and key.endswith("站"):
        key = key[:-1]
    return key


class SubwayNetwork:
    """In-memory subway network with graph model and data management."""

    def __init__(self, data: Optional[Dict[str, Any]] = None):
        if data is None:
            data = load_subway_data()
        self._station_lines: Dict[str, List[str]] = {}
        self._connections: List[Dict[str, Any]] = []
        self.invalid_records: List[str] = []
        self.load_warnings: List[str] = []
        self.station_to_number: Dict[str, int] = {}
        self.number_to_name: List[str] = []
        self.graph: Graph = Graph()
        self._station_index: Dict[str, str] = {}
        self._line_index: Dict[str, str] = {}
        self._load(data)
        self._rebuild()

    # ------------------------------------------------------------------
    # Loading and graph construction
    # ------------------------------------------------------------------
    def _load(self, data: Dict[str, Any]) -> None:
        if not isinstance(data, dict):
            raise DataError("Network data must be a dictionary")

        for index, record in enumerate(data.get("stations", [])):
            try:
                name = str(record["name"]).strip()
                lines = [str(line).strip() for line in record.get("lines", [])]
            except (KeyError, TypeError, AttributeError):
                self.invalid_records.append(f"Station record #{index} is malformed: {record!r}")
                continue
            if not name:
                self.invalid_records.append(f"Station record #{index} has an empty name")
                continue
            self._add_station(name, lines)

        for index, record in enumerate(data.get("connections", [])):
            try:
                src = str(record["source"]).strip()
                dst = str(record["dest"]).strip()
                line = str(record["line"]).strip()
                distance = int(record["distance"])
            except (KeyError, TypeError, ValueError):
                self.invalid_records.append(f"Connection record #{index} is malformed: {record!r}")
                continue
            if not src or not dst or not line:
                self.invalid_records.append(f"Connection record #{index} has empty fields")
                continue
            if distance < 0:
                self.invalid_records.append(
                    f"Connection {src}-{dst} on {line} has negative distance {distance}"
                )
                continue
            for endpoint in (src, dst):
                if endpoint not in self._station_lines:
                    self._add_station(endpoint, [line])
                    self.load_warnings.append(
                        f"Station '{endpoint}' referenced by a connection is missing from the station list"
                    )
                elif line not in self._station_lines[endpoint]:
                    self._station_lines[endpoint].append(line)
                    self.load_warnings.append(
                        f"Station '{endpoint}' is missing line '{line}' listed by a connection"
                    )
            self._connections.append(
                {"source": src, "dest": dst, "distance": distance, "line": line}
            )

    def _add_station(self, name: str, lines: List[str]) -> None:
        current = self._station_lines.setdefault(name, [])
        for line in lines:
            if line and line not in current:
                current.append(line)

    def _rebuild(self) -> None:
        """Assign station numbers and rebuild the graph and lookup indexes."""
        self.station_to_number = {}
        self.number_to_name = []
        for name in sorted(self._station_lines):
            self.station_to_number[name] = len(self.number_to_name)
            self.number_to_name.append(name)

        self.graph = Graph()
        for name in self.number_to_name:
            self.graph.set_station_lines(name, list(self._station_lines[name]))
            self.graph.add_vertex(self.station_to_number[name])
        for conn in self._connections:
            self.graph.add_edge(
                Edge(
                    self.station_to_number[conn["source"]],
                    self.station_to_number[conn["dest"]],
                    conn["distance"],
                    conn["line"],
                )
            )

        self._station_index = {}
        for name in self.number_to_name:
            self._station_index.setdefault(normalize_key(name), name)
        self._line_index = {}
        for line in self.line_names():
            self._line_index.setdefault(normalize_key(line), line)

    # ------------------------------------------------------------------
    # Lookup helpers
    # ------------------------------------------------------------------
    def standardize_station(self, name: str) -> Optional[str]:
        """Return the official station name matching ``name``, or None."""
        return self._station_index.get(normalize_key(name))

    def standardize_line(self, line: str) -> Optional[str]:
        """Return the official line name matching ``line``, or None."""
        return self._line_index.get(normalize_key(line))

    def station_names(self) -> List[str]:
        return list(self.number_to_name)

    def line_names(self) -> List[str]:
        lines: Set[str] = set()
        for station_lines in self._station_lines.values():
            lines.update(station_lines)
        for conn in self._connections:
            lines.add(conn["line"])
        return sorted(lines)

    def get_number(self, name: str) -> int:
        return self.station_to_number[name]

    def get_name(self, number: int) -> str:
        return self.number_to_name[number]

    def lines_of(self, name: str) -> List[str]:
        return list(self._station_lines.get(name, []))

    def stations_on_line(self, line: str) -> List[str]:
        canonical = self.standardize_line(line)
        if canonical is None:
            return []
        return sorted(name for name, lines in self._station_lines.items() if canonical in lines)

    def transfer_stations(self) -> List[str]:
        return [name for name in self.number_to_name if self.graph.is_transfer_station(name)]

    def connected_components(self) -> List[Set[int]]:
        """Return the connected components of the graph as sets of station numbers."""
        seen: Set[int] = set()
        components: List[Set[int]] = []
        for start in self.graph.vertices():
            if start in seen:
                continue
            component: Set[int] = set()
            queue = deque([start])
            seen.add(start)
            while queue:
                vertex = queue.popleft()
                component.add(vertex)
                for edge in self.graph.neighbors(vertex):
                    nxt = edge.other_end(vertex)
                    if nxt not in seen:
                        seen.add(nxt)
                        queue.append(nxt)
            components.append(component)
        return components

    # ------------------------------------------------------------------
    # Data update mechanisms
    # ------------------------------------------------------------------
    @staticmethod
    def _validate_distance(distance: Any) -> int:
        try:
            value = int(distance)
        except (TypeError, ValueError) as exc:
            raise DataError(f"Distance must be an integer number of meters: {distance!r}") from exc
        if value <= 0:
            raise DataError("Distance must be a positive number of meters")
        return value

    def add_line(self, line_name: str, stations: List[str], distances: List[int]) -> None:
        """Add a new subway line defined by an ordered station list and distances.

        Args:
            line_name: Name of the new line.
            stations: Ordered station names along the line (at least two).
            distances: Distances in meters between consecutive stations.
        """
        line_name = str(line_name).strip()
        if not line_name:
            raise DataError("Line name must not be empty")
        if self.standardize_line(line_name) is not None:
            raise DataError(f"Line '{line_name}' already exists")

        names = [str(s).strip() for s in stations]
        if len(names) < 2:
            raise DataError("A line needs at least two stations")
        if any(not n for n in names):
            raise DataError("Station names must not be empty")
        if len(distances) != len(names) - 1:
            raise DataError("Number of distances must be one less than the number of stations")
        validated = [self._validate_distance(d) for d in distances]

        canonical = []
        for name in names:
            canonical.append(self.standardize_station(name) or name)
        for a, b in zip(canonical, canonical[1:]):
            if a == b:
                raise DataError("Consecutive stations on a line must differ")

        for name in canonical:
            self._add_station(name, [line_name])
        for a, b, distance in zip(canonical, canonical[1:], validated):
            self._connections.append(
                {"source": a, "dest": b, "distance": distance, "line": line_name}
            )
        self._rebuild()

    def modify_station(
        self,
        old_name: str,
        new_name: Optional[str] = None,
        lines: Optional[List[str]] = None,
    ) -> str:
        """Rename a station and/or replace its line list.

        Returns:
            The resulting official station name.
        """
        old = self.standardize_station(old_name)
        if old is None:
            raise DataError(f"Station '{old_name}' does not exist")

        target = old
        if new_name is not None and str(new_name).strip():
            candidate = str(new_name).strip()
            existing = self.standardize_station(candidate)
            if existing is not None and existing != old:
                raise DataError(f"Station '{existing}' already exists")
            target = candidate

        if lines is not None:
            new_lines: List[str] = []
            for line in lines:
                line = str(line).strip()
                if line and line not in new_lines:
                    new_lines.append(line)
            if not new_lines:
                raise DataError("A station must belong to at least one line")
        else:
            new_lines = list(self._station_lines[old])

        for conn in self._connections:
            if conn["source"] == old or conn["dest"] == old:
                if conn["line"] not in new_lines:
                    raise DataError(
                        f"Station line list must keep '{conn['line']}' used by existing connections"
                    )

        self._station_lines.pop(old)
        self._station_lines[target] = new_lines
        for conn in self._connections:
            if conn["source"] == old:
                conn["source"] = target
            if conn["dest"] == old:
                conn["dest"] = target
        self._rebuild()
        return target

    def update_distance(
        self,
        src_name: str,
        dst_name: str,
        distance: Any,
        line: Optional[str] = None,
    ) -> int:
        """Update the distance between two adjacent stations.

        Returns:
            The number of connection records updated.
        """
        a = self.standardize_station(src_name)
        b = self.standardize_station(dst_name)
        if a is None or b is None:
            raise DataError("Both stations must exist")
        canonical_line = None
        if line is not None:
            canonical_line = self.standardize_line(line)
            if canonical_line is None:
                raise DataError(f"Line '{line}' does not exist")
        value = self._validate_distance(distance)

        matches = [
            conn
            for conn in self._connections
            if {conn["source"], conn["dest"]} == {a, b}
            and (canonical_line is None or conn["line"] == canonical_line)
        ]
        if not matches:
            raise DataError(f"No connection between '{a}' and '{b}' found")
        for conn in matches:
            conn["distance"] = value
        self._rebuild()
        return len(matches)

    # ------------------------------------------------------------------
    # Integrity check
    # ------------------------------------------------------------------
    def check_integrity(self) -> Tuple[List[str], List[str]]:
        """Run data integrity checks.

        Returns:
            A tuple ``(errors, warnings)`` of human-readable messages.
            The data passes when ``errors`` is empty.
        """
        errors: List[str] = list(self.invalid_records)
        warnings: List[str] = list(self.load_warnings)

        # Coverage of representative stations of main lines.
        for line, reps in MAIN_LINE_REPRESENTATIVES.items():
            if self.standardize_line(line) is None:
                warnings.append(f"Main line '{line}' is not present in the network data")
                continue
            for rep in reps:
                if self.standardize_station(rep) is None:
                    warnings.append(f"Representative station '{rep}' of {line} is missing")

        # Connection relationships and distance accuracy.
        seen: Set[Tuple[int, int, str]] = set()
        for conn in self._connections:
            src, dst, line, dist = conn["source"], conn["dest"], conn["line"], conn["distance"]
            label = f"{src}-{dst} on {line}"
            if src == dst:
                errors.append(f"Connection {label} links a station to itself")
            for endpoint in (src, dst):
                if line not in self._station_lines.get(endpoint, []):
                    errors.append(f"Station '{endpoint}' is not registered on line '{line}'")
            key = (min(src, dst), max(src, dst), line)
            if key in seen:
                warnings.append(f"Duplicate connection {label}")
            seen.add(key)
            if not (MIN_PLAUSIBLE_DISTANCE_M <= dist <= MAX_PLAUSIBLE_DISTANCE_M):
                warnings.append(
                    f"Distance of {label} is {dist} m, outside plausible range "
                    f"{MIN_PLAUSIBLE_DISTANCE_M}-{MAX_PLAUSIBLE_DISTANCE_M} m"
                )

        # Station data quality and graph connectivity.
        for name, lines in self._station_lines.items():
            if not lines:
                warnings.append(f"Station '{name}' is not assigned to any line")
        for name in self.number_to_name:
            if not self.graph.neighbors(self.station_to_number[name]):
                warnings.append(f"Station '{name}' has no connections")
        components = self.connected_components()
        if len(components) > 1:
            sizes = sorted((len(c) for c in components), reverse=True)
            warnings.append(
                f"Network is split into {len(components)} disconnected components (sizes {sizes})"
            )

        return errors, warnings
