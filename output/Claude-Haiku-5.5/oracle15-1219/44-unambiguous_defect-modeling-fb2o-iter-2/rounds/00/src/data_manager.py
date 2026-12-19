"""
Data management for the Beijing Subway network.

``DataManager`` loads the dataset from ``subway_data.json``, builds the
``Graph`` and the station-number mappings, performs integrity checks, and
offers update operations (adding lines, modifying stations, updating
distances). After every update the graph is rebuilt so queries always see
the latest data.
"""

import re
from typing import Any, Dict, List, Optional, Set, Tuple

from data_loader import DATA_FILE_PATH, load_subway_data, save_subway_data
from models import Edge, Graph

# Main lines and representative line names that must be covered by the data.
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

# Plausible range for an inter-station distance in meters.
MIN_DISTANCE_M = 1
MAX_DISTANCE_M = 20000

_NORMALIZE_RE = re.compile(r"[\s\-_'.]+")


def normalize_name(name: str) -> str:
    """Normalize a name for loose comparison (case, spaces, hyphens, apostrophes ignored)."""
    return _NORMALIZE_RE.sub("", name).lower()


def _is_valid_distance(value: Any) -> bool:
    """Return True if value is an integer-like distance in the plausible range."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    return MIN_DISTANCE_M <= value <= MAX_DISTANCE_M


class DataManager:
    """Load, validate, query and update the subway network data."""

    def __init__(self, data_source: str = DATA_FILE_PATH) -> None:
        self.data_source = data_source
        self.last_check_passed = False
        self.skipped_connections: List[str] = []
        self._data: Dict[str, Any] = {"stations": [], "connections": []}
        self.station_to_number: Dict[str, int] = {}
        self.number_to_station: Dict[int, str] = {}
        self._normalized_index: Dict[str, str] = {}
        self.graph = Graph()
        self.load()

    # ------------------------------------------------------------------ loading

    def load(self) -> None:
        """(Re)load the dataset from the data source and rebuild the graph."""
        self._data = load_subway_data(self.data_source)
        self._rebuild()

    def _rebuild(self) -> None:
        """Rebuild the graph and station mappings from the in-memory dataset."""
        graph = Graph()
        station_to_number: Dict[str, int] = {}
        number_to_station: Dict[int, str] = {}
        normalized_index: Dict[str, str] = {}

        for station in self._data["stations"]:
            name = station.get("name")
            if not isinstance(name, str) or name in station_to_number:
                continue
            number = len(station_to_number)
            station_to_number[name] = number
            number_to_station[number] = name
            normalized_index.setdefault(normalize_name(name), name)
            graph.set_station_number(name, number)
            graph.set_station_lines(name, list(station.get("lines", [])))

        skipped: List[str] = []
        for conn in self._data["connections"]:
            src = conn.get("source")
            dst = conn.get("dest")
            line = conn.get("line")
            if src not in station_to_number or dst not in station_to_number:
                skipped.append(f"{src} -> {dst} ({line}): unknown station")
                continue
            try:
                graph.add_edge(
                    Edge(
                        station_to_number[src],
                        station_to_number[dst],
                        int(conn["distance"]),
                        str(line),
                    )
                )
            except (ValueError, KeyError, TypeError) as exc:
                skipped.append(f"{src} -> {dst} ({line}): {exc}")

        self.station_to_number = station_to_number
        self.number_to_station = number_to_station
        self._normalized_index = normalized_index
        self.skipped_connections = skipped
        self.graph = graph

    # ------------------------------------------------------------------ lookups

    def resolve_station(self, name: Optional[str]) -> Optional[str]:
        """
        Map user input to the official station name.

        Exact matches win; otherwise a loose comparison ignoring case, spaces,
        hyphens and apostrophes is used. Returns None if nothing matches.
        """
        if not name or not name.strip():
            return None
        stripped = name.strip()
        if stripped in self.station_to_number:
            return stripped
        key = normalize_name(stripped)
        if not key:
            return None
        return self._normalized_index.get(key)

    def resolve_line(self, name: Optional[str]) -> Optional[str]:
        """Map user input to an official line name (case-insensitive); None if unknown."""
        if not name or not name.strip():
            return None
        stripped = name.strip()
        lines = self.line_names()
        if stripped in lines:
            return stripped
        key = normalize_name(stripped)
        for line in lines:
            if normalize_name(line) == key:
                return line
        return None

    def station_names(self) -> List[str]:
        """Return all official station names sorted alphabetically."""
        return sorted(self.station_to_number)

    def station_exists(self, name: str) -> bool:
        """Return True if the exact official station name exists."""
        return name in self.station_to_number

    def get_station_lines(self, name: str) -> List[str]:
        """Return the lines served by a station (empty list if unknown)."""
        return list(self.graph.station_lines.get(name, []))

    def get_line_stations(self, line: str) -> List[str]:
        """Return the station names that serve a line, in dataset order."""
        return [name for name, lines in self.graph.station_lines.items() if line in lines]

    def line_names(self) -> List[str]:
        """Return all known line names sorted alphabetically."""
        names: Set[str] = set()
        for lines in self.graph.station_lines.values():
            names.update(lines)
        for conn in self._data["connections"]:
            if conn.get("line"):
                names.add(conn["line"])
        return sorted(names)

    def _find_station(self, name: str) -> Dict[str, Any]:
        """Return the raw station record with the given name or raise KeyError."""
        for station in self._data["stations"]:
            if station.get("name") == name:
                return station
        raise KeyError(f"Station '{name}' not found")

    # ------------------------------------------------------------------ checks

    def _count_components(self) -> int:
        """Count connected components of the station graph."""
        seen: Set[int] = set()
        components = 0
        for start in self.graph.adj:
            if start in seen:
                continue
            components += 1
            stack = [start]
            seen.add(start)
            while stack:
                node = stack.pop()
                for edge in self.graph.adj.get(node, []):
                    if edge.dest not in seen:
                        seen.add(edge.dest)
                        stack.append(edge.dest)
        return components

    def check_data(self) -> Tuple[bool, List[str]]:
        """
        Run the data integrity checks.

        Checks performed:
            * coverage of representative stations of the main lines
            * station records (duplicates, missing lines)
            * connection integrity (known endpoints, lines served, duplicates,
              isolated stations, connectivity)
            * distance accuracy (numeric and within a plausible range)

        Returns:
            Tuple ``(passed, issues)``; ``issues`` is a list of human-readable messages.
        """
        issues: List[str] = []

        # 1. coverage of main lines
        for line in REQUIRED_LINES:
            count = len(self.get_line_stations(line))
            if count == 0:
                issues.append(f"Coverage: no stations found for main line '{line}'")
            elif count < 2:
                issues.append(f"Coverage: line '{line}' has only {count} station(s)")

        # 2. station records
        seen_names: Set[str] = set()
        for station in self._data["stations"]:
            name = station.get("name")
            if name in seen_names:
                issues.append(f"Station: duplicate station name '{name}'")
            seen_names.add(name)
            if not station.get("lines"):
                issues.append(f"Station: '{name}' has no line affiliation")

        # 3. connection integrity
        for msg in self.skipped_connections:
            issues.append(f"Connection: {msg}")

        seen_pairs: Set[Tuple[frozenset, str]] = set()
        for conn in self._data["connections"]:
            src = conn.get("source")
            dst = conn.get("dest")
            line = conn.get("line")
            key = (frozenset((src, dst)), line)
            if key in seen_pairs:
                issues.append(f"Connection: duplicate connection {src} - {dst} on '{line}'")
            seen_pairs.add(key)
            for end in (src, dst):
                if end in self.graph.station_lines and line not in self.graph.station_lines[end]:
                    issues.append(f"Connection: line '{line}' is not served by station '{end}'")

        for name, number in self.station_to_number.items():
            if not self.graph.adj.get(number):
                issues.append(f"Connection: station '{name}' has no connections")

        components = self._count_components()
        if components > 1:
            issues.append(f"Connectivity: network has {components} disconnected components")

        # 4. distance accuracy
        for conn in self._data["connections"]:
            distance = conn.get("distance")
            if not _is_valid_distance(distance):
                issues.append(
                    f"Distance: invalid distance {distance!r} between "
                    f"'{conn.get('source')}' and '{conn.get('dest')}'"
                )
            elif distance > MAX_DISTANCE_M:
                issues.append(
                    f"Distance: suspicious distance {distance} m between "
                    f"'{conn.get('source')}' and '{conn.get('dest')}'"
                )

        passed = not issues
        self.last_check_passed = passed
        return passed, issues

    # ------------------------------------------------------------------ updates

    def add_line(self, line_name: str, station_names: List[str], distances: List[int]) -> None:
        """
        Add a new line made of consecutive stations.

        Args:
            line_name: Name of the new line (must not exist yet).
            station_names: Ordered station names of the line (at least two).
                Unknown stations are created; known ones gain the new line.
            distances: Distances in meters between consecutive stations.

        Raises:
            ValueError: If the input is inconsistent.
        """
        line_name = (line_name or "").strip()
        if not line_name:
            raise ValueError("Line name must not be empty")
        if line_name in self.line_names():
            raise ValueError(f"Line '{line_name}' already exists")
        names = [s.strip() for s in station_names]
        if len(names) < 2:
            raise ValueError("A line needs at least two stations")
        if len({normalize_name(n) for n in names}) != len(names):
            raise ValueError("Station names on a line must be unique")
        if len(distances) != len(names) - 1:
            raise ValueError("Number of distances must equal number of stations minus one")
        for d in distances:
            if not _is_valid_distance(d):
                raise ValueError(f"Invalid distance {d!r}; must be between {MIN_DISTANCE_M} and {MAX_DISTANCE_M} m")

        existing = {s.get("name"): s for s in self._data["stations"]}
        for name in names:
            if name in existing:
                station = existing[name]
                lines = list(station.get("lines", []))
                if line_name not in lines:
                    lines.append(line_name)
                station["lines"] = lines
            else:
                new_station = {"name": name, "lines": [line_name]}
                self._data["stations"].append(new_station)
                existing[name] = new_station

        for a, b, d in zip(names, names[1:], distances):
            self._data["connections"].append(
                {"source": a, "dest": b, "distance": int(d), "line": line_name}
            )
        self._rebuild()

    def modify_station(self, name: str, new_name: Optional[str] = None,
                       lines: Optional[List[str]] = None) -> None:
        """
        Modify a station's name and/or its lines.

        Raises:
            KeyError: If the station does not exist.
            ValueError: If the new name is already used.
        """
        station = self._find_station(name)
        if new_name and new_name.strip() and new_name.strip() != name:
            new_name = new_name.strip()
            if any(s.get("name") == new_name for s in self._data["stations"]):
                raise ValueError(f"Station '{new_name}' already exists")
            station["name"] = new_name
            for conn in self._data["connections"]:
                if conn.get("source") == name:
                    conn["source"] = new_name
                if conn.get("dest") == name:
                    conn["dest"] = new_name
        if lines is not None:
            station["lines"] = [str(x) for x in lines]
        self._rebuild()

    def update_distance(self, source: str, dest: str, distance: int, line: Optional[str] = None) -> int:
        """
        Update the distance of connections between two stations.

        Args:
            source: One endpoint station name.
            dest: The other endpoint station name.
            distance: New distance in meters.
            line: Optional line filter; if None all matching connections are updated.

        Returns:
            Number of connections updated.

        Raises:
            ValueError: If the distance is invalid.
            KeyError: If no matching connection exists.
        """
        if not _is_valid_distance(distance):
            raise ValueError(f"Invalid distance {distance!r}")
        matches = [
            c for c in self._data["connections"]
            if {c.get("source"), c.get("dest")} == {source, dest}
            and (line is None or c.get("line") == line)
        ]
        if not matches:
            raise KeyError(f"No connection between '{source}' and '{dest}'")
        for conn in matches:
            conn["distance"] = int(distance)
        self._rebuild()
        return len(matches)

    def save(self, path: Optional[str] = None) -> None:
        """Persist the current dataset to a JSON file (defaults to the data source)."""
        save_subway_data(self._data, path or self.data_source)
