"""Data management: integrity checks and data update operations.

The manager keeps the raw dataset dictionary as the source of truth. Every
update modifies the raw data and rebuilds the in-memory network.
"""

import json
from collections import deque

from data_loader import DATA_FILE_PATH, load_subway_data
from subway_network import SubwayNetwork

# Main lines that must be represented in the dataset.
REQUIRED_MAIN_LINES = (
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

# Plausible range for a single inter-station segment (meters).
MIN_SEGMENT_DISTANCE_M = 50
MAX_SEGMENT_DISTANCE_M = 10000


class DataManager:
    """Manages the subway dataset and the network built from it.

    Attributes:
        source_file: Path of the data file the dataset was loaded from.
        data: Raw dataset dictionary.
        version: Dataset version string.
        network: The current ``SubwayNetwork``.
        last_check_passed: Result of the most recent integrity check.
    """

    def __init__(self, path=DATA_FILE_PATH, data=None):
        self.source_file = path
        self.data = data if data is not None else load_subway_data(path)
        self.version = str(self.data.get("version", "1.0"))
        self.network = SubwayNetwork.from_data(self.data)
        self.last_check_passed = False

    def rebuild(self):
        """Rebuild the network from the raw dataset."""
        self.network = SubwayNetwork.from_data(self.data)

    def _find_station_entry(self, name):
        """Return the raw station dict with this name, or None."""
        for entry in self.data.get("stations", []):
            if isinstance(entry, dict) and entry.get("name") == name:
                return entry
        return None

    def check_integrity(self):
        """Run data integrity checks.

        Checks performed:
            * Coverage of the required main lines.
            * Station data (names present, lines assigned, no duplicates).
            * Connection integrity (endpoints exist, lines match, no duplicates, no self-loops).
            * Distance accuracy (numeric and within a plausible range).
            * Network connectivity (no isolated stations or disconnected parts).

        Returns:
            list[str]: Human-readable issues; empty when all checks pass.
        """
        issues = []
        stations = [e for e in self.data.get("stations", []) if isinstance(e, dict)]
        connections = [c for c in self.data.get("connections", []) if isinstance(c, dict)]
        station_names = {e.get("name") for e in stations}

        # Coverage of main lines.
        covered_lines = {c.get("line") for c in connections}
        for line in REQUIRED_MAIN_LINES:
            if line not in covered_lines:
                issues.append(f"Coverage: main line '{line}' is not present in the network")

        # Station data.
        seen = set()
        for entry in stations:
            name = entry.get("name")
            if not name:
                issues.append("Station data: a station has no name")
                continue
            if name in seen:
                issues.append(f"Station data: duplicate station '{name}'")
            seen.add(name)
            if not entry.get("lines"):
                issues.append(f"Station data: station '{name}' has no line affiliation")

        # Connection integrity and distance accuracy.
        pairs = set()
        for index, conn in enumerate(connections, start=1):
            src = conn.get("source")
            dst = conn.get("dest")
            line = conn.get("line")
            label = f"connection #{index} ({src} - {dst})"
            if src not in station_names:
                issues.append(f"Connection integrity: {label} source station does not exist")
            if dst not in station_names:
                issues.append(f"Connection integrity: {label} destination station does not exist")
            if src == dst:
                issues.append(f"Connection integrity: {label} is a self-loop")
            for name in (src, dst):
                entry = next((e for e in stations if e.get("name") == name), None)
                if entry is not None and line not in (entry.get("lines") or []):
                    issues.append(f"Connection integrity: {label} line '{line}' is not served by '{name}'")
            pair = frozenset((src, dst))
            if pair in pairs:
                issues.append(f"Connection integrity: {label} is a duplicate connection")
            pairs.add(pair)

            distance = conn.get("distance")
            if isinstance(distance, bool) or not isinstance(distance, (int, float)):
                issues.append(f"Distance accuracy: {label} distance is not a number")
            elif distance < MIN_SEGMENT_DISTANCE_M or distance > MAX_SEGMENT_DISTANCE_M:
                issues.append(
                    f"Distance accuracy: {label} distance {distance} m is outside "
                    f"[{MIN_SEGMENT_DISTANCE_M}, {MAX_SEGMENT_DISTANCE_M}] m"
                )

        # Connectivity of the built graph.
        graph = self.network.graph
        for vertex in graph.vertices():
            if not graph.adj(vertex):
                issues.append(f"Connectivity: station '{self.network.name_of(vertex)}' has no connections")
        vertices = graph.vertices()
        if vertices:
            visited = set()
            components = 0
            for start in vertices:
                if start in visited:
                    continue
                components += 1
                queue = deque([start])
                visited.add(start)
                while queue:
                    node = queue.popleft()
                    for edge in graph.adj(node):
                        nxt = edge.other(node)
                        if nxt not in visited:
                            visited.add(nxt)
                            queue.append(nxt)
            if components > 1:
                issues.append(f"Connectivity: network consists of {components} disconnected parts")

        self.last_check_passed = not issues
        return issues

    def add_line(self, line_name, station_names, distances_m):
        """Add a new line with an ordered station sequence.

        Args:
            line_name: Name of the new line.
            station_names: Ordered list of station names (at least two).
            distances_m: Segment distances in meters, one per consecutive pair.

        Raises:
            ValueError: On invalid or duplicate input.
        """
        name = str(line_name).strip()
        if not name:
            raise ValueError("Line name must not be empty")
        if any(name in (c.get("line"),) for c in self.data.get("connections", []) if isinstance(c, dict)):
            raise ValueError(f"Line '{name}' already exists")
        if len(station_names) < 2:
            raise ValueError("A line needs at least two stations")
        if len(distances_m) != len(station_names) - 1:
            raise ValueError("One distance is required for each pair of consecutive stations")
        for d in distances_m:
            if isinstance(d, bool) or not isinstance(d, (int, float)) or d <= 0:
                raise ValueError("Distances must be positive numbers")

        for station in station_names:
            entry = self._find_station_entry(station)
            if entry is None:
                self.data.setdefault("stations", []).append({"name": station, "lines": [name]})
            elif name not in entry.setdefault("lines", []):
                entry["lines"].append(name)

        for index, distance in enumerate(distances_m):
            self.data.setdefault("connections", []).append({
                "source": station_names[index],
                "dest": station_names[index + 1],
                "distance": int(round(distance)),
                "line": name,
            })
        self.rebuild()

    def update_station(self, old_name, new_name=None, lines=None):
        """Rename a station and/or replace its line affiliations.

        Raises:
            KeyError: If the station does not exist.
            ValueError: If the new name is already used.
        """
        entry = self._find_station_entry(old_name)
        if entry is None:
            raise KeyError(f"Unknown station: {old_name}")
        if new_name and new_name != old_name:
            if self._find_station_entry(new_name) is not None:
                raise ValueError(f"Station '{new_name}' already exists")
            entry["name"] = new_name
            for conn in self.data.get("connections", []):
                if conn.get("source") == old_name:
                    conn["source"] = new_name
                if conn.get("dest") == old_name:
                    conn["dest"] = new_name
        if lines is not None:
            entry["lines"] = [str(line) for line in lines]
        self.rebuild()

    def update_distance(self, station_a, station_b, distance_m):
        """Update the distance of an existing connection.

        Raises:
            ValueError: If the distance is not positive.
            KeyError: If no connection exists between the two stations.
        """
        if isinstance(distance_m, bool) or not isinstance(distance_m, (int, float)) or distance_m <= 0:
            raise ValueError("Distance must be a positive number")
        for conn in self.data.get("connections", []):
            if {conn.get("source"), conn.get("dest")} == {station_a, station_b}:
                conn["distance"] = int(round(distance_m))
                self.rebuild()
                return
        raise KeyError(f"No connection between '{station_a}' and '{station_b}'")

    def save(self, path=None):
        """Write the current dataset to a JSON file (defaults to the source file)."""
        target = path or self.source_file
        with open(target, "w", encoding="utf-8") as handle:
            json.dump(self.data, handle, ensure_ascii=False, indent=2)
