"""Subway network data management.

Provides:

* ``SubwayNetwork``: holds the raw dataset, builds the ``Graph`` and the
  station-name/number mappings, resolves station names, and supports data
  updates (adding lines, modifying stations, updating distances).
* ``DataIntegrityChecker``: validates station coverage, connection integrity
  and distance accuracy.
"""

import copy
from collections import deque

from data_loader import DATA_FILE_PATH, load_subway_data, save_subway_data
from models import Edge, Graph

# Main lines that must be represented in the dataset.
MAIN_LINES = [
    "Line 1", "Line 2", "Line 4", "Line 5", "Line 6", "Line 8", "Line 10",
    "Line 13", "Line 14", "Line 15", "Changping Line", "Yizhuang Line",
    "Fangshan Line", "Airport Line",
]

# Minimum number of stations expected to represent each main line.
MIN_STATIONS_PER_MAIN_LINE = 2

# Plausible range for a distance between adjacent stations, in meters.
MIN_REASONABLE_DISTANCE_M = 1
MAX_REASONABLE_DISTANCE_M = 5000


class DataIntegrityChecker:
    """Checks the consistency and completeness of a subway dataset.

    Attributes:
        data: The dataset dictionary being validated.
        errors: List of error messages found by the last run.
        warnings: List of non-fatal warnings found by the last run.
    """

    def __init__(self, data):
        self.data = data
        self.errors = []
        self.warnings = []

    @property
    def is_valid(self) -> bool:
        """True if no errors were found."""
        return not self.errors

    def run(self) -> bool:
        """Run all checks and return True if the dataset is valid."""
        self.errors = []
        self.warnings = []
        stations = self.data.get("stations", [])
        connections = self.data.get("connections", [])
        self._check_coverage(stations, connections)
        self._check_connections(stations, connections)
        self._check_distances(connections)
        return self.is_valid

    def _check_coverage(self, stations, connections):
        names = [s.get("name") for s in stations]
        if len(set(names)) != len(names):
            self.errors.append("Duplicate station names found in station data")
        for line in MAIN_LINES:
            on_line = [s for s in stations if line in s.get("lines", [])]
            if len(on_line) < MIN_STATIONS_PER_MAIN_LINE:
                self.errors.append(
                    f"Coverage: main line '{line}' has only {len(on_line)} representative station(s)")
            if not any(c.get("line") == line for c in connections):
                self.errors.append(f"Coverage: main line '{line}' has no connections")

    def _check_connections(self, stations, connections):
        station_map = {s.get("name"): set(s.get("lines", [])) for s in stations}
        seen_pairs = set()
        adjacency = {name: set() for name in station_map}

        for index, conn in enumerate(connections):
            src, dst, line = conn.get("source"), conn.get("dest"), conn.get("line")
            label = f"connection #{index} ({src} - {dst}, {line})"
            if src not in station_map or dst not in station_map:
                self.errors.append(f"Integrity: {label} references an unknown station")
                continue
            if src == dst:
                self.errors.append(f"Integrity: {label} connects a station to itself")
                continue
            if line not in station_map[src] or line not in station_map[dst]:
                self.errors.append(f"Integrity: {label} line is not served by both stations")
            pair = (frozenset((src, dst)), line)
            if pair in seen_pairs:
                self.errors.append(f"Integrity: duplicate {label}")
            seen_pairs.add(pair)
            adjacency[src].add(dst)
            adjacency[dst].add(src)

        for name, lines in station_map.items():
            if not lines:
                self.warnings.append(f"Station '{name}' is not assigned to any line")
            if not adjacency[name]:
                self.warnings.append(f"Station '{name}' has no connections")

        if station_map:
            start = next(iter(station_map))
            seen = {start}
            queue = deque([start])
            while queue:
                current = queue.popleft()
                for nxt in adjacency[current]:
                    if nxt not in seen:
                        seen.add(nxt)
                        queue.append(nxt)
            unreachable = set(station_map) - seen
            if unreachable:
                self.errors.append(
                    f"Integrity: {len(unreachable)} station(s) are not connected to the network")

    def _check_distances(self, connections):
        for index, conn in enumerate(connections):
            distance = conn.get("distance")
            label = f"connection #{index} ({conn.get('source')} - {conn.get('dest')})"
            if isinstance(distance, bool) or not isinstance(distance, (int, float)):
                self.errors.append(f"Accuracy: {label} has a non-numeric distance")
                continue
            if distance < MIN_REASONABLE_DISTANCE_M or distance > MAX_REASONABLE_DISTANCE_M:
                self.errors.append(
                    f"Accuracy: {label} distance {distance} m is outside the plausible range "
                    f"[{MIN_REASONABLE_DISTANCE_M}, {MAX_REASONABLE_DISTANCE_M}]")

    def report(self) -> str:
        """Return a human-readable summary of the last check run."""
        lines = ["Data integrity check: " + ("PASSED" if self.is_valid else "FAILED")]
        for error in self.errors:
            lines.append(f"  ERROR: {error}")
        for warning in self.warnings:
            lines.append(f"  WARNING: {warning}")
        if self.is_valid and not self.warnings:
            lines.append("  No problems found.")
        return "\n".join(lines)


class SubwayNetwork:
    """Subway network model built from the raw dataset.

    Attributes:
        data: Deep copy of the raw dataset (``stations`` and ``connections``).
        station_to_number: dict mapping official station name -> station number.
        number_to_name: dict mapping station number -> official station name.
        graph: The weighted Graph built from the dataset.
    """

    def __init__(self, data):
        self.data = copy.deepcopy(data)
        self.station_to_number = {}
        self.number_to_name = {}
        self.graph = Graph()
        self.rebuild()

    @classmethod
    def from_file(cls, path=DATA_FILE_PATH):
        """Create a network by loading the dataset from ``path``."""
        return cls(load_subway_data(path))

    def rebuild(self):
        """Rebuild the graph and the name/number mappings from ``self.data``.

        Raises:
            ValueError: If the data contains duplicate stations or connections
                referencing unknown stations.
        """
        station_to_number = {}
        number_to_name = {}
        graph = Graph()

        for entry in self.data["stations"]:
            name = entry["name"]
            if name in station_to_number:
                raise ValueError(f"Duplicate station name '{name}'")
            number = len(station_to_number)
            station_to_number[name] = number
            number_to_name[number] = name
            graph.add_node(number)
            graph.set_station_lines(name, entry.get("lines", []))

        for conn in self.data["connections"]:
            src, dst = conn["source"], conn["dest"]
            if src not in station_to_number or dst not in station_to_number:
                raise ValueError(f"Connection references unknown station: {src} - {dst}")
            graph.add_edge(Edge(station_to_number[src], station_to_number[dst],
                                conn["distance"], conn["line"]))

        self.station_to_number = station_to_number
        self.number_to_name = number_to_name
        self.graph = graph

    def station_names(self):
        """Return a sorted list of official station names."""
        return sorted(self.station_to_number)

    def has_station(self, name) -> bool:
        """Return True if ``name`` is an official station name."""
        return name in self.station_to_number

    def resolve_station(self, name):
        """Standardize a user-supplied station name.

        Whitespace is normalised, a trailing "站" is accepted, and matching is
        case-insensitive.

        Returns:
            The official station name, or None if no station matches.
        """
        if name is None:
            return None
        cleaned = " ".join(str(name).split())
        if not cleaned:
            return None
        if cleaned in self.station_to_number:
            return cleaned
        if cleaned.endswith("站"):
            base = cleaned[:-1].rstrip()
            if base in self.station_to_number:
                return base
        lowered = cleaned.lower()
        for official in self.station_to_number:
            if official.lower() == lowered:
                return official
        return None

    def number_of(self, name) -> int:
        """Return the station number for an official station name."""
        return self.station_to_number[name]

    def name_of(self, number) -> str:
        """Return the official station name for a station number."""
        return self.number_to_name[number]

    def lines_of(self, name):
        """Return the lines serving a station."""
        return self.graph.lines_of(name)

    def _find_station_entry(self, name):
        for entry in self.data["stations"]:
            if entry["name"] == name:
                return entry
        return None

    def add_line(self, line_name, station_names, distances):
        """Add a new line with an ordered station sequence.

        Stations that do not yet exist are created; existing stations gain the
        new line. ``distances[i]`` is the distance in meters between
        ``station_names[i]`` and ``station_names[i+1]``.

        Raises:
            ValueError: On invalid input or if the line already exists.
        """
        if not line_name or not str(line_name).strip():
            raise ValueError("Line name must not be empty")
        if len(station_names) < 2:
            raise ValueError("A line needs at least two stations")
        if len(set(station_names)) != len(station_names):
            raise ValueError("A line must not list the same station twice")
        if len(distances) != len(station_names) - 1:
            raise ValueError("Exactly one distance per adjacent station pair is required")
        for dist in distances:
            if isinstance(dist, bool) or not isinstance(dist, (int, float)) or dist <= 0:
                raise ValueError("Distances must be positive numbers")
        if any(c["line"] == line_name for c in self.data["connections"]):
            raise ValueError(f"Line '{line_name}' already exists")

        for name in station_names:
            entry = self._find_station_entry(name)
            if entry is None:
                self.data["stations"].append({"name": name, "lines": [line_name]})
            elif line_name not in entry.get("lines", []):
                entry.setdefault("lines", []).append(line_name)

        for i, dist in enumerate(distances):
            self.data["connections"].append({
                "source": station_names[i],
                "dest": station_names[i + 1],
                "distance": int(dist),
                "line": line_name,
            })
        self.rebuild()

    def update_station(self, name, new_name=None, lines=None):
        """Modify a station's name and/or its line affiliations.

        Raises:
            ValueError: If the station does not exist or the new name is taken.
        """
        entry = self._find_station_entry(name)
        if entry is None:
            raise ValueError(f"Station '{name}' does not exist")
        if new_name and new_name != name and self._find_station_entry(new_name) is not None:
            raise ValueError(f"Station '{new_name}' already exists")

        if lines is not None:
            entry["lines"] = list(lines)
        if new_name and new_name != name:
            entry["name"] = new_name
            for conn in self.data["connections"]:
                if conn["source"] == name:
                    conn["source"] = new_name
                if conn["dest"] == name:
                    conn["dest"] = new_name
        self.rebuild()

    def update_distance(self, station_a, station_b, distance, line=None) -> int:
        """Update the distance between two adjacent stations.

        Args:
            station_a: First station name.
            station_b: Second station name.
            distance: New distance in meters (positive).
            line: Optionally restrict the update to connections on this line.

        Returns:
            The number of connections updated.

        Raises:
            ValueError: If the distance is invalid or no matching connection exists.
        """
        if isinstance(distance, bool) or not isinstance(distance, (int, float)) or distance <= 0:
            raise ValueError("Distance must be a positive number")
        pair = {station_a, station_b}
        matches = [
            c for c in self.data["connections"]
            if {c["source"], c["dest"]} == pair and (line is None or c["line"] == line)
        ]
        if not matches:
            raise ValueError(f"No connection found between '{station_a}' and '{station_b}'")
        for conn in matches:
            conn["distance"] = int(distance)
        self.rebuild()
        return len(matches)

    def check_integrity(self) -> DataIntegrityChecker:
        """Run the data integrity checks and return the checker with results."""
        checker = DataIntegrityChecker(self.data)
        checker.run()
        return checker

    def save(self, path=DATA_FILE_PATH):
        """Persist the current dataset to a JSON file."""
        save_subway_data(self.data, path)
