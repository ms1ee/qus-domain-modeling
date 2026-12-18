"""
Subway network management.

Builds the weighted directed graph from the dataset, maintains station numbering
and line information, supports data updates (adding lines, modifying stations,
updating distances) and runs data integrity checks.
"""

import difflib
import math
import re
from collections import Counter
from typing import Dict, List, Optional, Tuple

from data_loader import DATA_FILE_PATH, load_subway_data
from models import DataIntegrityReport, Edge, Graph, Line, Station

# Main lines expected to be present in the network.
MAIN_LINES = (
    "Line 1", "Line 2", "Line 4", "Line 5", "Line 6", "Line 8", "Line 10",
    "Line 13", "Line 14", "Line 15", "Changping Line", "Yizhuang Line",
    "Fangshan Line", "Airport Line",
)

# Minimum similarity required to accept a non-exact station name.
MATCH_THRESHOLD = 0.2
# Distances above this (meters) are flagged as implausible by the integrity check.
MAX_PLAUSIBLE_DISTANCE_M = 10000.0


def normalize_station_name(name: str) -> str:
    """Normalise a station name for lenient comparison (case, spaces, trailing '站')."""
    text = re.sub(r"\s+", "", str(name)).lower()
    if text.endswith("站"):
        text = text[:-1]
    return text


def _as_distance(value) -> Optional[float]:
    """Return a positive finite distance, or None if the value is invalid."""
    if isinstance(value, bool):
        return None
    try:
        distance = float(value)
    except (TypeError, ValueError):
        return None
    if math.isnan(distance) or math.isinf(distance) or distance <= 0:
        return None
    return distance


def _line_code(line_name: str) -> str:
    """Short code for a line, e.g. 'Line 1' -> 'L1'."""
    match = re.fullmatch(r"Line (\d+)", line_name)
    return f"L{match.group(1)}" if match else line_name


class SubwayNetwork:
    """
    The Beijing Subway network model.

    Attributes:
        name: Network name.
        data_source: Origin of the data (file path or description).
        last_check_passed: Result of the most recent integrity check.
        graph: Graph instance (station numbers are the node identifiers).
        station_to_number: Mapping station name -> station number.
        number_to_station: Mapping station number -> station name.
        lines: Mapping line name -> list of station names on that line.
    """

    def __init__(self, data: Optional[dict] = None, data_source: Optional[str] = None):
        if data is None:
            data = load_subway_data(DATA_FILE_PATH)
            data_source = DATA_FILE_PATH
        if not isinstance(data, dict):
            raise ValueError("network data must be a dictionary")

        self.name = "Beijing Subway"
        self.data_source = data_source or "<in-memory data>"
        self.last_check_passed = False

        self._stations: List[dict] = []
        self._connections: List[dict] = []
        for entry in data.get("stations", []):
            self._stations.append({
                "name": str(entry["name"]),
                "lines": [str(line) for line in entry.get("lines", [])],
            })
        for conn in data.get("connections", []):
            self._connections.append({
                "source": str(conn["source"]),
                "dest": str(conn["dest"]),
                "distance": conn["distance"],
                "line": str(conn["line"]),
            })

        self.graph = Graph()
        self.station_to_number: Dict[str, int] = {}
        self.number_to_station: Dict[int, str] = {}
        self.lines: Dict[str, List[str]] = {}
        self._build()

    # ------------------------------------------------------------------ build
    def _declared_lines_map(self) -> Dict[str, List[str]]:
        """Map each declared station name to its lines (duplicates merged)."""
        mapping: Dict[str, List[str]] = {}
        for entry in self._stations:
            lines = mapping.setdefault(entry["name"], [])
            for line in entry["lines"]:
                if line not in lines:
                    lines.append(line)
        return mapping

    def _build(self) -> None:
        """(Re)build the graph, numbering and line indexes from the raw data."""
        mapping = self._declared_lines_map()
        for conn in self._connections:
            for end in (conn["source"], conn["dest"]):
                mapping.setdefault(end, [conn["line"]])

        self.graph = Graph()
        self.station_to_number = {}
        self.number_to_station = {}
        for name, lines in mapping.items():
            number = len(self.station_to_number)
            self.station_to_number[name] = number
            self.number_to_station[number] = name
            self.graph.add_node(number)
            self.graph.set_station_lines(name, lines)

        self.lines = {}
        for conn in self._connections:
            stations = self.lines.setdefault(conn["line"], [])
            for end in (conn["source"], conn["dest"]):
                if end not in stations:
                    stations.append(end)
        for name, lines in mapping.items():
            for line in lines:
                stations = self.lines.setdefault(line, [])
                if name not in stations:
                    stations.append(name)

        for conn in self._connections:
            weight = _as_distance(conn["distance"])
            if weight is None:
                continue  # invalid distances are reported by check_integrity()
            self.graph.add_edge(Edge(
                self.station_to_number[conn["source"]],
                self.station_to_number[conn["dest"]],
                weight,
                conn["line"],
            ))

    # --------------------------------------------------------------- queries
    def station_names(self) -> List[str]:
        """Sorted list of all station names."""
        return sorted(self.station_to_number.keys())

    def has_station(self, name: str) -> bool:
        """Return True if the exact station name exists."""
        return name in self.station_to_number

    def get_station_number(self, name: str) -> int:
        """Return the station number for an exact station name."""
        try:
            return self.station_to_number[name]
        except KeyError:
            raise KeyError(f"unknown station: '{name}'") from None

    def get_station_name(self, number: int) -> str:
        """Return the station name for a station number."""
        try:
            return self.number_to_station[number]
        except KeyError:
            raise KeyError(f"unknown station number: {number}") from None

    def get_station(self, name: str) -> Station:
        """Return a Station description for an exact station name."""
        number = self.get_station_number(name)
        lines = list(self.graph.station_lines.get(name, []))
        return Station(name=name, station_number=number,
                       is_transfer_station=len(lines) > 1, lines=lines)

    def get_line_names(self) -> List[str]:
        """Names of all lines in the network."""
        return list(self.lines.keys())

    def get_lines(self) -> List[Line]:
        """All lines as Line objects."""
        return [Line(name=name, code=_line_code(name)) for name in self.lines]

    def get_line_stations(self, line_name: str) -> List[str]:
        """Stations served by a line, in discovery order."""
        if line_name not in self.lines:
            raise KeyError(f"unknown line: '{line_name}'")
        return list(self.lines[line_name])

    def resolve_station(self, query: str) -> Tuple[str, str, float]:
        """
        Match user input to an official station name.

        Returns:
            (official_name, match_kind, score) where match_kind is one of
            "exact", "normalized" or "nearest". Score is the similarity in [0, 1].

        Raises:
            ValueError: If the input is empty or the network has no stations.
        """
        text = "" if query is None else str(query).strip()
        if not text:
            raise ValueError("station name is empty")
        if not self.station_to_number:
            raise ValueError("the network contains no stations")
        if text in self.station_to_number:
            return text, "exact", 1.0

        normalized: Dict[str, str] = {}
        for name in self.station_to_number:
            normalized.setdefault(normalize_station_name(name), name)

        key = normalize_station_name(text)
        if key in normalized:
            return normalized[key], "normalized", 1.0

        best_name, best_score = None, -1.0
        for norm, name in normalized.items():
            score = difflib.SequenceMatcher(None, key, norm).ratio()
            if score > best_score:
                best_name, best_score = name, score
        return best_name, "nearest", best_score

    # --------------------------------------------------------------- updates
    def _ensure_entry(self, name: str) -> dict:
        """Return the declared station entry for ``name``, creating it if needed."""
        for entry in self._stations:
            if entry["name"] == name:
                return entry
        entry = {"name": name, "lines": []}
        self._stations.append(entry)
        return entry

    def _require_station(self, name: str) -> str:
        if name not in self.station_to_number:
            raise KeyError(f"unknown station: '{name}'")
        return name

    def add_line(self, line_name: str, station_names: List[str], distances_m: List[float],
                 bidirectional: bool = True) -> None:
        """
        Add a new line made of consecutive existing stations.

        Args:
            line_name: Name of the new line (must not already exist).
            station_names: Ordered list of existing station names.
            distances_m: Distances in meters between consecutive stations.
            bidirectional: If True, add connections in both directions.
        """
        line_name = str(line_name).strip()
        if not line_name:
            raise ValueError("line name cannot be empty")
        if line_name in self.lines:
            raise ValueError(f"line already exists: '{line_name}'")
        stations = [str(name) for name in station_names]
        if len(stations) < 2:
            raise ValueError("a line needs at least two stations")
        if len(set(stations)) != len(stations):
            raise ValueError("a line cannot visit the same station twice")
        for name in stations:
            self._require_station(name)
        distances = list(distances_m)
        if len(distances) != len(stations) - 1:
            raise ValueError("exactly one distance per consecutive station pair is required")

        parsed = []
        for value in distances:
            distance = _as_distance(value)
            if distance is None:
                raise ValueError(f"invalid distance: {value!r}")
            parsed.append(int(round(distance)))

        for index, distance in enumerate(parsed):
            self._connections.append({"source": stations[index], "dest": stations[index + 1],
                                      "distance": distance, "line": line_name})
            if bidirectional:
                self._connections.append({"source": stations[index + 1], "dest": stations[index],
                                          "distance": distance, "line": line_name})
        for name in stations:
            entry = self._ensure_entry(name)
            if line_name not in entry["lines"]:
                entry["lines"].append(line_name)

        self.last_check_passed = False
        self._build()

    def update_station(self, name: str, new_name: Optional[str] = None,
                       lines: Optional[List[str]] = None) -> None:
        """Rename a station and/or replace its list of lines."""
        official = self._require_station(name)
        entry = self._ensure_entry(official)
        if lines is not None:
            entry["lines"] = [str(line) for line in lines]
        if new_name is not None:
            new_name = str(new_name).strip()
            if not new_name:
                raise ValueError("new station name cannot be empty")
            if new_name != official:
                if new_name in self.station_to_number:
                    raise ValueError(f"station already exists: '{new_name}'")
                entry["name"] = new_name
                for conn in self._connections:
                    if conn["source"] == official:
                        conn["source"] = new_name
                    if conn["dest"] == official:
                        conn["dest"] = new_name
        self.last_check_passed = False
        self._build()

    def update_distance(self, source: str, dest: str, distance_m: float,
                        line: Optional[str] = None) -> int:
        """
        Update the distance of existing connections from ``source`` to ``dest``.

        Returns:
            int: Number of connections updated.
        """
        value = _as_distance(distance_m)
        if value is None:
            raise ValueError(f"invalid distance: {distance_m!r}")
        matches = [conn for conn in self._connections
                   if conn["source"] == source and conn["dest"] == dest
                   and (line is None or conn["line"] == line)]
        if not matches:
            raise KeyError(f"no connection from '{source}' to '{dest}'")
        for conn in matches:
            conn["distance"] = int(round(value))
        self.last_check_passed = False
        self._build()
        return len(matches)

    # ------------------------------------------------------------- integrity
    def check_integrity(self) -> DataIntegrityReport:
        """
        Run data integrity checks: station/line coverage, connection
        consistency and distance accuracy.
        """
        issues: List[str] = []
        declared_lines = self._declared_lines_map()

        counts = Counter(entry["name"] for entry in self._stations)
        for name, count in counts.items():
            if count > 1:
                issues.append(f"Station '{name}' is declared {count} times")

        # Line coverage.
        all_lines = set()
        for lines in declared_lines.values():
            all_lines.update(lines)
        for conn in self._connections:
            all_lines.add(conn["line"])
        for main_line in MAIN_LINES:
            if main_line not in all_lines:
                issues.append(f"Main line '{main_line}' is missing from the network data")
            elif len(self.lines.get(main_line, [])) < 2:
                issues.append(f"Main line '{main_line}' has fewer than 2 stations")

        # Station data.
        for name, lines in declared_lines.items():
            if not lines:
                issues.append(f"Station '{name}' does not belong to any line")
        for name in self.station_to_number:
            if name not in declared_lines:
                issues.append(f"Station '{name}' is referenced by a connection but not declared")

        # Connection integrity and distance accuracy.
        seen = set()
        for index, conn in enumerate(self._connections, 1):
            src, dst, line = conn["source"], conn["dest"], conn["line"]
            label = f"connection #{index} ({src} -> {dst}, {line})"
            for end in (src, dst):
                if end not in declared_lines:
                    issues.append(f"{label}: station '{end}' is not declared")
            if src == dst:
                issues.append(f"{label}: connects a station to itself")
            for end in (src, dst):
                if line not in declared_lines.get(end, []):
                    issues.append(f"{label}: line '{line}' does not serve station '{end}'")
            value = _as_distance(conn["distance"])
            if value is None:
                issues.append(f"{label}: distance {conn['distance']!r} is not a positive number")
            elif value > MAX_PLAUSIBLE_DISTANCE_M:
                issues.append(f"{label}: distance {value:.0f} m is implausibly large")
            key = (src, dst, line)
            if key in seen:
                issues.append(f"{label}: duplicate connection")
            seen.add(key)

        # Connectivity.
        connected = set()
        for conn in self._connections:
            connected.add(conn["source"])
            connected.add(conn["dest"])
        for name in self.station_to_number:
            if name not in connected:
                issues.append(f"Station '{name}' has no connections")

        passed = not issues
        self.last_check_passed = passed
        return DataIntegrityReport(passed=passed, issues=issues)
