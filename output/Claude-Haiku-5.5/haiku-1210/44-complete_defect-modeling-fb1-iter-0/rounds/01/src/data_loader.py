"""Data loading, graph construction, data management and integrity checks.

The network data is read from ``subway_data.json`` located next to this file.
"""

import json
import os
from collections import deque

from src.models import Edge, Graph

DATA_FILE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "subway_data.json")

# Main lines expected to be covered by the network data.
REQUIRED_LINES = (
    "Line 1", "Line 2", "Line 4", "Line 5", "Line 6", "Line 8", "Line 10",
    "Line 13", "Line 14", "Line 15", "Changping Line", "Yizhuang Line",
    "Fangshan Line", "Airport Line",
)

# Range of distances (meters) considered plausible between adjacent stations.
PLAUSIBLE_MIN_DISTANCE_M = 100
PLAUSIBLE_MAX_DISTANCE_M = 10000


def load_subway_data(path: str = DATA_FILE_PATH) -> dict:
    """Load and minimally validate the subway JSON data file."""
    with open(path, "r", encoding="utf-8") as handle:
        data = json.load(handle)
    if not isinstance(data, dict):
        raise ValueError("Subway data must be a JSON object")
    for key in ("stations", "connections"):
        if not isinstance(data.get(key), list):
            raise ValueError(f"Subway data must contain a '{key}' list")
    return data


def build_graph(data: dict) -> Graph:
    """Build a Graph from the parsed subway data.

    Station numbers are assigned here (0..n-1 in file order).
    """
    graph = Graph()
    for number, station in enumerate(data["stations"]):
        name = station["name"]
        graph.register_station(name, number)
        graph.set_station_lines(name, station.get("lines", []))

    for index, connection in enumerate(data["connections"]):
        try:
            source = graph.station_number(connection["source"])
            dest = graph.station_number(connection["dest"])
        except KeyError as exc:
            raise ValueError(f"Connection #{index} references unknown station: {exc}") from None
        graph.add_edge(Edge(source, dest, connection["distance"], connection["line"]))
    return graph


class DataIntegrityChecker:
    """Runs coverage, connection and distance checks on the subway data."""

    def __init__(self) -> None:
        self.last_check_passed = False
        self.errors: list = []
        self.warnings: list = []

    def check(self, data: dict) -> bool:
        """Run all checks. Returns True if no errors were found."""
        self.errors = []
        self.warnings = []
        stations = data.get("stations", [])
        connections = data.get("connections", [])
        names = self._check_stations(stations)
        self._check_connections(stations, connections)
        self._check_coverage(stations, connections)
        self._check_connectivity(connections, names)
        self.last_check_passed = not self.errors
        return self.last_check_passed

    def _check_stations(self, stations: list) -> list:
        names = []
        for index, station in enumerate(stations):
            name = station.get("name") if isinstance(station, dict) else None
            if not isinstance(name, str) or not name.strip():
                self.errors.append(f"Station #{index} has no valid name")
                continue
            names.append(name)
            lines = station.get("lines")
            if not isinstance(lines, list) or not lines:
                self.errors.append(f"Station '{name}' is not assigned to any line")
        for name in sorted({n for n in names if names.count(n) > 1}):
            self.errors.append(f"Duplicate station name '{name}'")
        return list(dict.fromkeys(names))

    def _check_connections(self, stations: list, connections: list) -> None:
        station_lines = {}
        for station in stations:
            if isinstance(station, dict) and isinstance(station.get("name"), str):
                station_lines[station["name"]] = set(station.get("lines") or [])

        seen = set()
        for index, conn in enumerate(connections):
            if not isinstance(conn, dict):
                self.errors.append(f"Connection #{index} is not an object")
                continue
            src = conn.get("source")
            dst = conn.get("dest")
            line = conn.get("line")
            distance = conn.get("distance")
            label = f"Connection #{index} ({src} - {dst}, {line})"

            for endpoint in (src, dst):
                if endpoint not in station_lines:
                    self.errors.append(f"{label}: station '{endpoint}' is not defined")
            if src == dst:
                self.errors.append(f"{label}: source and destination are the same station")

            if (isinstance(distance, bool) or not isinstance(distance, (int, float))
                    or distance != distance or distance <= 0):
                self.errors.append(f"{label}: invalid distance {distance!r}")
            elif not PLAUSIBLE_MIN_DISTANCE_M <= distance <= PLAUSIBLE_MAX_DISTANCE_M:
                self.warnings.append(f"{label}: distance {distance} m is outside the "
                                     f"plausible range")

            if src in station_lines and dst in station_lines:
                if line not in station_lines[src] or line not in station_lines[dst]:
                    self.errors.append(f"{label}: line is not served by both endpoints")

            key = (frozenset((str(src), str(dst))), line)
            if key in seen:
                self.errors.append(f"{label}: duplicate connection")
            seen.add(key)

    def _check_coverage(self, stations: list, connections: list) -> None:
        all_lines = set()
        station_count = {}
        for station in stations:
            if not isinstance(station, dict):
                continue
            for line in station.get("lines") or []:
                all_lines.add(line)
                station_count[line] = station_count.get(line, 0) + 1
        for conn in connections:
            if isinstance(conn, dict):
                all_lines.add(conn.get("line"))

        for line in REQUIRED_LINES:
            if line not in all_lines:
                self.errors.append(f"Main line '{line}' is missing from station data")
            elif station_count.get(line, 0) < 2:
                self.warnings.append(f"Main line '{line}' has fewer than 2 stations")

    def _check_connectivity(self, connections: list, names: list) -> None:
        adjacency = {name: set() for name in names}
        for conn in connections:
            if not isinstance(conn, dict):
                continue
            src, dst = conn.get("source"), conn.get("dest")
            if src in adjacency and dst in adjacency:
                adjacency[src].add(dst)
                adjacency[dst].add(src)

        isolated = [n for n in names if not adjacency[n]]
        if isolated:
            self.warnings.append(f"{len(isolated)} station(s) have no connections: "
                                 + ", ".join(isolated[:5]))
        if not names:
            return
        visited = {names[0]}
        queue = deque([names[0]])
        while queue:
            current = queue.popleft()
            for neighbour in adjacency[current]:
                if neighbour not in visited:
                    visited.add(neighbour)
                    queue.append(neighbour)
        unreachable = [n for n in names if n not in visited]
        if unreachable:
            self.errors.append(f"Network is disconnected: {len(unreachable)} station(s) "
                               f"unreachable from '{names[0]}'")

    def format_report(self) -> str:
        """Return a human-readable summary of the last check."""
        status = "PASSED" if self.last_check_passed else "FAILED"
        lines = [f"Data integrity check: {status}",
                 f"Errors: {len(self.errors)}"]
        lines += [f"  [ERROR] {message}" for message in self.errors]
        lines.append(f"Warnings: {len(self.warnings)}")
        lines += [f"  [WARN] {message}" for message in self.warnings]
        return "\n".join(lines)


class DataManager:
    """Loads, queries and updates the subway network data."""

    def __init__(self, data_source_path: str = DATA_FILE_PATH) -> None:
        self.data_source_path = data_source_path
        self.data = None
        self.graph = None
        self.integrity_checker = DataIntegrityChecker()

    def load(self) -> Graph:
        """Load the data file and build the network graph."""
        self.data = load_subway_data(self.data_source_path)
        self.graph = build_graph(self.data)
        return self.graph

    def get_graph(self) -> Graph:
        """Return the graph, loading the data first if necessary."""
        if self.graph is None:
            self.load()
        return self.graph

    def _require_data(self) -> dict:
        if self.data is None:
            self.load()
        return self.data

    def station_names(self) -> list:
        """Return all station names sorted alphabetically."""
        return sorted(s["name"] for s in self._require_data()["stations"])

    def line_names(self) -> list:
        """Return all line names found in the data, sorted."""
        data = self._require_data()
        lines = set()
        for station in data["stations"]:
            lines.update(station.get("lines", []))
        for conn in data["connections"]:
            lines.add(conn["line"])
        return sorted(lines)

    def _find_station(self, name: str):
        for station in self._require_data()["stations"]:
            if station["name"] == name:
                return station
        return None

    def _rebuild(self) -> None:
        self.graph = build_graph(self.data)

    @staticmethod
    def _validate_distance(distance) -> None:
        if (isinstance(distance, bool) or not isinstance(distance, (int, float))
                or distance <= 0):
            raise ValueError("Distance must be a positive number of meters")

    def add_line(self, line_name: str, station_names: list, distances: list) -> None:
        """Add a new line with its ordered stations and consecutive distances.

        Unknown stations are created; existing stations gain the new line.
        """
        if not line_name or not isinstance(line_name, str):
            raise ValueError("Line name must be a non-empty string")
        if line_name in self.line_names():
            raise ValueError(f"Line '{line_name}' already exists")
        if len(station_names) < 2:
            raise ValueError("A line needs at least two stations")
        if len(set(station_names)) != len(station_names):
            raise ValueError("Station sequence must not contain duplicates")
        if len(distances) != len(station_names) - 1:
            raise ValueError("Exactly one distance per consecutive station pair is required")
        for distance in distances:
            self._validate_distance(distance)

        data = self._require_data()
        for name in station_names:
            station = self._find_station(name)
            if station is None:
                station = {"name": name, "lines": []}
                data["stations"].append(station)
            if line_name not in station["lines"]:
                station["lines"].append(line_name)
        for index, distance in enumerate(distances):
            data["connections"].append({
                "source": station_names[index],
                "dest": station_names[index + 1],
                "distance": distance,
                "line": line_name,
            })
        self._rebuild()

    def modify_station(self, old_name: str, new_name: str = None, lines: list = None) -> None:
        """Rename a station and/or replace its list of lines."""
        data = self._require_data()
        station = self._find_station(old_name)
        if station is None:
            raise KeyError(f"Unknown station: {old_name}")
        if new_name and new_name != old_name:
            if self._find_station(new_name) is not None:
                raise ValueError(f"Station '{new_name}' already exists")
            station["name"] = new_name
            for conn in data["connections"]:
                if conn["source"] == old_name:
                    conn["source"] = new_name
                if conn["dest"] == old_name:
                    conn["dest"] = new_name
        if lines is not None:
            station["lines"] = list(lines)
        self._rebuild()

    def update_distance(self, source: str, dest: str, distance, line: str = None) -> int:
        """Update the distance between two adjacent stations.

        Returns the number of connections updated.
        """
        self._validate_distance(distance)
        data = self._require_data()
        matches = [
            conn for conn in data["connections"]
            if {conn["source"], conn["dest"]} == {source, dest}
            and (line is None or conn["line"] == line)
        ]
        if not matches:
            raise KeyError(f"No connection between '{source}' and '{dest}'")
        for conn in matches:
            conn["distance"] = distance
        self._rebuild()
        return len(matches)

    def check_integrity(self) -> bool:
        """Run the data integrity checks."""
        return self.integrity_checker.check(self._require_data())

    def integrity_report(self) -> str:
        """Return the report of the last integrity check."""
        return self.integrity_checker.format_report()

    def save(self, path: str = None) -> str:
        """Write the (possibly updated) data back to a JSON file."""
        target = path or self.data_source_path
        with open(target, "w", encoding="utf-8") as handle:
            json.dump(self._require_data(), handle, ensure_ascii=False, indent=2)
        return target
