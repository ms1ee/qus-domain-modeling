"""Data management for the Beijing Subway network.

Responsibilities:
    * Load ``subway_data.json`` and build the Graph (station numbers are
      assigned here, as the caller of ``Graph``).
    * Run data integrity checks (coverage, connections, distances).
    * Provide data update operations (add a line, modify a station, update a
      distance) and save the data back to disk.
"""

import json
from collections import deque

from data_loader import DATA_FILE_PATH, DataError, load_subway_data
from models import Edge, Graph

# Representative lines that must be covered by the dataset.
REPRESENTATIVE_LINES = (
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

# Distances above this threshold (meters) between adjacent stations are flagged.
MAX_REASONABLE_SEGMENT_M = 10000


def _is_number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool)


class DataManager:
    """Manage subway network data and the derived Graph.

    Attributes:
        data_source_path: Path of the JSON data file.
        data: Raw dict loaded from the JSON file (mutable by update methods).
        graph: The Graph built from ``data``.
        last_check_result: Summary string of the last integrity check.
    """

    def __init__(self, data_source_path=DATA_FILE_PATH):
        self.data_source_path = data_source_path
        self.data = {"stations": [], "connections": []}
        self.graph = Graph()
        self.last_check_result = ""

    # ------------------------------------------------------------------
    # Loading and graph construction
    # ------------------------------------------------------------------
    def load(self):
        """Load the data file and build the graph.

        Raises:
            DataError: If the file is missing or malformed.
        """
        self.data = load_subway_data(self.data_source_path)
        self.rebuild_graph()
        return self.graph

    def rebuild_graph(self):
        """Rebuild the Graph from ``self.data``.

        Raises:
            DataError: If stations or connections are invalid.
        """
        graph = Graph()
        seen = set()

        for index, station in enumerate(self.data["stations"]):
            if not isinstance(station, dict):
                raise DataError(f"station #{index + 1} must be an object")
            name = station.get("name")
            if not isinstance(name, str) or not name.strip():
                raise DataError(f"station #{index + 1} has no valid name")
            if name in seen:
                raise DataError(f"duplicate station name '{name}'")
            lines = station.get("lines", [])
            if not isinstance(lines, list) or not all(isinstance(x, str) for x in lines):
                raise DataError(f"station '{name}' has invalid lines")
            seen.add(name)
            graph.add_station(name, f"S{index + 1:04d}")
            graph.set_station_lines(name, lines)

        for index, conn in enumerate(self.data["connections"]):
            if not isinstance(conn, dict):
                raise DataError(f"connection #{index + 1} must be an object")
            source = conn.get("source")
            dest = conn.get("dest")
            distance = conn.get("distance")
            line = conn.get("line")
            if source not in seen or dest not in seen:
                raise DataError(
                    f"connection #{index + 1} references unknown station "
                    f"'{source}' or '{dest}'"
                )
            if not _is_number(distance) or distance <= 0:
                raise DataError(
                    f"connection {source}-{dest} has invalid distance {distance!r}"
                )
            if not isinstance(line, str) or not line:
                raise DataError(f"connection {source}-{dest} has no line name")
            try:
                graph.add_edge(
                    Edge(
                        graph.station_to_number[source],
                        graph.station_to_number[dest],
                        distance,
                        line,
                    )
                )
            except ValueError as exc:
                raise DataError(f"connection {source}-{dest}: {exc}") from exc

        self.graph = graph

    # ------------------------------------------------------------------
    # Integrity checks
    # ------------------------------------------------------------------
    def check_integrity(self):
        """Run data integrity checks.

        Returns:
            list[str]: Human-readable issue descriptions (empty if all checks pass).
        """
        issues = []
        stations = [s for s in self.data.get("stations", []) if isinstance(s, dict)]
        connections = [c for c in self.data.get("connections", []) if isinstance(c, dict)]

        station_names = {s.get("name") for s in stations}
        station_lines = {
            s.get("name"): set(s.get("lines", []) or []) for s in stations
        }
        lines_from_stations = set()
        for lines in station_lines.values():
            lines_from_stations |= lines
        lines_from_connections = {c.get("line") for c in connections}
        all_lines = lines_from_stations | lines_from_connections

        # 1. Coverage of representative lines.
        for line in REPRESENTATIVE_LINES:
            if line not in all_lines:
                issues.append(f"[coverage] representative line '{line}' is not covered")
        if not stations:
            issues.append("[coverage] no stations defined")

        # 2. Connection integrity.
        pair_seen = {}
        neighbors = {name: set() for name in station_names}
        for index, conn in enumerate(connections, 1):
            a, b, line = conn.get("source"), conn.get("dest"), conn.get("line")
            label = f"connection #{index} ({a} - {b})"
            if a == b:
                issues.append(f"[connection] {label} is a self-loop")
                continue
            missing = [x for x in (a, b) if x not in station_names]
            if missing:
                issues.append(f"[connection] {label} references unknown station(s) {missing}")
                continue
            for endpoint in (a, b):
                if line not in station_lines.get(endpoint, set()):
                    issues.append(
                        f"[connection] {label}: station '{endpoint}' is not listed "
                        f"as served by line '{line}'"
                    )
            key = tuple(sorted((a, b)))
            if key in pair_seen:
                previous = pair_seen[key]
                if previous.get("distance") != conn.get("distance"):
                    issues.append(
                        f"[distance] {label} conflicts with an earlier connection "
                        f"({previous.get('distance')} vs {conn.get('distance')} m)"
                    )
                else:
                    issues.append(f"[connection] {label} is a duplicate connection")
            else:
                pair_seen[key] = conn
            neighbors[a].add(b)
            neighbors[b].add(a)

        # 3. Distance accuracy.
        for index, conn in enumerate(connections, 1):
            distance = conn.get("distance")
            label = f"connection #{index} ({conn.get('source')} - {conn.get('dest')})"
            if not _is_number(distance) or distance <= 0:
                issues.append(f"[distance] {label} has invalid distance {distance!r}")
            elif distance > MAX_REASONABLE_SEGMENT_M:
                issues.append(
                    f"[distance] {label} distance {distance} m is suspiciously large"
                )

        # 4. Connectivity.
        isolated = [name for name in station_names if not neighbors.get(name)]
        for name in isolated:
            issues.append(f"[connectivity] station '{name}' has no connections")
        visited = set()
        components = 0
        for name in station_names:
            if name in visited or not neighbors.get(name):
                continue
            components += 1
            queue = deque([name])
            visited.add(name)
            while queue:
                current = queue.popleft()
                for nxt in neighbors.get(current, ()):
                    if nxt not in visited:
                        visited.add(nxt)
                        queue.append(nxt)
        if components > 1:
            issues.append(
                f"[connectivity] network is split into {components} disconnected components"
            )

        summary = (
            f"{len(stations)} stations, {len(connections)} connections, "
            f"{len(all_lines)} lines"
        )
        if issues:
            self.last_check_result = f"FAILED ({len(issues)} issue(s)); {summary}"
        else:
            self.last_check_result = f"PASSED; {summary}"
        return issues

    # ------------------------------------------------------------------
    # Data updates
    # ------------------------------------------------------------------
    def _find_station(self, name):
        for station in self.data["stations"]:
            if station.get("name") == name:
                return station
        return None

    def add_line(self, line_name, station_names, distances):
        """Add a new line through the given ordered stations.

        Args:
            line_name: Name of the new line.
            station_names: Ordered station names (new or existing).
            distances: Distances in meters between consecutive stations.

        Raises:
            DataError: On invalid input or if the line already exists.
        """
        line_name = (line_name or "").strip()
        if not line_name:
            raise DataError("line name must not be empty")
        existing_lines = {
            line for s in self.data["stations"] for line in s.get("lines", [])
        } | {c.get("line") for c in self.data["connections"]}
        if line_name in existing_lines:
            raise DataError(f"line '{line_name}' already exists")
        if len(station_names) < 2:
            raise DataError("a line needs at least two stations")
        if len(distances) != len(station_names) - 1:
            raise DataError("distances must have one entry per consecutive station pair")
        for d in distances:
            if not _is_number(d) or d <= 0:
                raise DataError(f"invalid distance {d!r}")
        if len(set(station_names)) != len(station_names):
            raise DataError("station sequence contains duplicates")

        for name in station_names:
            station = self._find_station(name)
            if station is None:
                self.data["stations"].append({"name": name, "lines": [line_name]})
            elif line_name not in station.setdefault("lines", []):
                station["lines"].append(line_name)

        for index, distance in enumerate(distances):
            self.data["connections"].append(
                {
                    "source": station_names[index],
                    "dest": station_names[index + 1],
                    "distance": distance,
                    "line": line_name,
                }
            )
        self.rebuild_graph()

    def modify_station(self, old_name, new_name=None, lines=None):
        """Rename a station and/or replace its line list.

        Raises:
            DataError: If the station does not exist or the new name is taken.
        """
        station = self._find_station(old_name)
        if station is None:
            raise DataError(f"station '{old_name}' does not exist")
        if new_name and new_name != old_name:
            if self._find_station(new_name) is not None:
                raise DataError(f"station '{new_name}' already exists")
            station["name"] = new_name
            for conn in self.data["connections"]:
                if conn.get("source") == old_name:
                    conn["source"] = new_name
                if conn.get("dest") == old_name:
                    conn["dest"] = new_name
        if lines is not None:
            station["lines"] = list(dict.fromkeys(lines))
        self.rebuild_graph()

    def update_distance(self, name_a, name_b, distance_m):
        """Update the distance of every connection between two stations.

        Raises:
            DataError: If the distance is invalid or no connection exists.
        """
        if not _is_number(distance_m) or distance_m <= 0:
            raise DataError(f"invalid distance {distance_m!r}")
        updated = 0
        for conn in self.data["connections"]:
            if {conn.get("source"), conn.get("dest")} == {name_a, name_b}:
                conn["distance"] = distance_m
                updated += 1
        if updated == 0:
            raise DataError(f"no connection between '{name_a}' and '{name_b}'")
        self.rebuild_graph()

    def save(self, path=None):
        """Write the current data to a JSON file and return the path used."""
        target = path or self.data_source_path
        with open(target, "w", encoding="utf-8") as fh:
            json.dump(self.data, fh, ensure_ascii=False, indent=2)
        return target
