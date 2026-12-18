"""Subway network management.

Builds the weighted graph from the dataset, resolves station names,
performs data integrity checks and supports data updates (adding lines,
modifying stations and updating distances). Every update rebuilds the graph.

Each listed connection is usable in both directions: if the reverse
connection is not explicitly listed, a reverse edge is added to the graph.
"""

import copy
import difflib
from collections import Counter

try:
    from .models import Edge, Graph
except ImportError:  # imported as a top-level module (src/ on sys.path)
    from models import Edge, Graph

# Representative main lines that must be present in the dataset.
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
MIN_DISTANCE_M = 1
MAX_DISTANCE_M = 10000


class SubwayNetwork:
    """In-memory subway network built from the raw dataset.

    Attributes:
        data: Deep copy of the raw dataset (``stations`` and ``connections``).
        graph: The ``Graph`` instance with numbered stations.
        station_to_number: Mapping of station name to station number.
        number_to_name: Mapping of station number to station name.
    """

    def __init__(self, data):
        if not isinstance(data, dict):
            raise ValueError("Subway data must be a dictionary")
        self.data = copy.deepcopy(data)
        self.data.setdefault("stations", [])
        self.data.setdefault("connections", [])
        self.graph = Graph()
        self.station_to_number = {}
        self.number_to_name = {}
        self._folded = {}
        self.rebuild()

    # ----- construction --------------------------------------------------

    def rebuild(self):
        """(Re)build the graph and lookup tables from the raw data."""
        lines_by_station = {}
        for entry in self.data["stations"]:
            name = entry["name"]
            lines = lines_by_station.setdefault(name, [])
            for line in entry.get("lines", []):
                if line not in lines:
                    lines.append(line)

        connections = self.data["connections"]
        for conn in connections:
            for name in (conn["source"], conn["dest"]):
                lines_by_station.setdefault(name, [])
            for name in (conn["source"], conn["dest"]):
                if conn["line"] not in lines_by_station[name]:
                    lines_by_station[name].append(conn["line"])

        names = sorted(lines_by_station)
        self.station_to_number = {name: idx for idx, name in enumerate(names)}
        self.number_to_name = {idx: name for name, idx in self.station_to_number.items()}
        self._folded = {}
        for name in names:
            self._folded.setdefault(name.casefold(), name)

        graph = Graph()
        for name in names:
            graph.set_station_lines(name, lines_by_station[name])
            graph.add_vertex(self.station_to_number[name])

        listed = {(c["source"], c["dest"], c["line"]) for c in connections}
        for conn in connections:
            src = self.station_to_number[conn["source"]]
            dst = self.station_to_number[conn["dest"]]
            distance = int(conn["distance"])
            graph.add_edge(Edge(src, dst, distance, conn["line"]))
            # Connections are two-way: add the reverse edge unless it is listed.
            if (conn["dest"], conn["source"], conn["line"]) not in listed:
                graph.add_edge(Edge(dst, src, distance, conn["line"]))
        self.graph = graph

    # ----- lookups -------------------------------------------------------

    def station_names(self):
        """Return a sorted list of all station names."""
        return sorted(self.station_to_number)

    def lines(self):
        """Return a sorted list of all line names."""
        result = set()
        for lines in self.graph.station_lines.values():
            result.update(lines)
        return sorted(result)

    def stations_on_line(self, line):
        """Return a sorted list of station names served by ``line``."""
        return sorted(
            name for name, lines in self.graph.station_lines.items() if line in lines
        )

    def name_of(self, number):
        """Return the station name for a station number."""
        return self.number_to_name[number]

    def number_of(self, name):
        """Return the station number for an exact station name."""
        return self.station_to_number[name]

    def find_station(self, name, cutoff=0.5):
        """Resolve a user-supplied station name.

        Exact and case-insensitive matches are preferred; otherwise the closest
        official name is returned (fuzzy match).

        Returns:
            tuple | None: ``(official_name, is_exact)`` or None if no match.
        """
        if not name or not name.strip():
            return None
        query = name.strip()
        if query in self.station_to_number:
            return query, True
        folded = query.casefold()
        if folded in self._folded:
            return self._folded[folded], True
        matches = difflib.get_close_matches(folded, list(self._folded), n=1, cutoff=cutoff)
        if matches:
            return self._folded[matches[0]], False
        return None

    # ----- updates -------------------------------------------------------

    @staticmethod
    def _validate_distance(distance):
        if isinstance(distance, bool) or not isinstance(distance, int):
            raise ValueError(f"Distance must be an integer number of meters, got {distance!r}")
        if not MIN_DISTANCE_M <= distance <= MAX_DISTANCE_M:
            raise ValueError(
                f"Distance {distance} m is outside the plausible range "
                f"[{MIN_DISTANCE_M}, {MAX_DISTANCE_M}]"
            )

    def _entry(self, name, create=False):
        """Return the station entry dict for ``name``, optionally creating it."""
        for entry in self.data["stations"]:
            if entry["name"] == name:
                entry.setdefault("lines", [])
                return entry
        if not create:
            raise KeyError(f"Unknown station '{name}'")
        entry = {"name": name, "lines": []}
        self.data["stations"].append(entry)
        return entry

    def add_line(self, line_name, station_list, distances, bidirectional=True):
        """Add a new line through an ordered list of stations.

        Args:
            line_name: Name of the new line.
            station_list: Ordered station names of the line (at least two).
            distances: Distances in meters between consecutive stations.
            bidirectional: If True, add connections in both directions.

        Raises:
            ValueError: On duplicate line names or invalid input.
        """
        line_name = (line_name or "").strip()
        if not line_name:
            raise ValueError("Line name must not be empty")
        if line_name in self.lines():
            raise ValueError(f"Line '{line_name}' already exists")
        if len(station_list) < 2:
            raise ValueError("A line needs at least two stations")
        if len(distances) != len(station_list) - 1:
            raise ValueError("Number of distances must equal number of station gaps")
        for distance in distances:
            self._validate_distance(distance)

        for name in station_list:
            entry = self._entry(name, create=True)
            if line_name not in entry["lines"]:
                entry["lines"].append(line_name)

        for idx, distance in enumerate(distances):
            src, dst = station_list[idx], station_list[idx + 1]
            self.data["connections"].append(
                {"source": src, "dest": dst, "distance": int(distance), "line": line_name}
            )
            if bidirectional:
                self.data["connections"].append(
                    {"source": dst, "dest": src, "distance": int(distance), "line": line_name}
                )
        self.rebuild()

    def modify_station(self, old_name, new_name=None, lines=None):
        """Rename a station and/or replace its declared lines.

        Raises:
            KeyError: If the station does not exist.
            ValueError: If the new name is already used.
        """
        if old_name not in self.station_to_number:
            raise KeyError(f"Unknown station '{old_name}'")
        entry = self._entry(old_name, create=True)
        if new_name and new_name != old_name:
            if new_name in self.station_to_number:
                raise ValueError(f"Station '{new_name}' already exists")
            entry["name"] = new_name
            for conn in self.data["connections"]:
                if conn["source"] == old_name:
                    conn["source"] = new_name
                if conn["dest"] == old_name:
                    conn["dest"] = new_name
        if lines is not None:
            entry["lines"] = list(lines)
        self.rebuild()

    def update_distance(self, source, dest, distance, bidirectional=True):
        """Update the distance of an existing connection.

        Raises:
            KeyError: If no matching connection exists.
            ValueError: If the distance is invalid.
        """
        self._validate_distance(distance)
        matches = []
        for conn in self.data["connections"]:
            if conn["source"] == source and conn["dest"] == dest:
                matches.append(conn)
            elif bidirectional and conn["source"] == dest and conn["dest"] == source:
                matches.append(conn)
        if not matches:
            raise KeyError(f"No connection between '{source}' and '{dest}'")
        for conn in matches:
            conn["distance"] = int(distance)
        self.rebuild()

    # ----- integrity -----------------------------------------------------

    def check_integrity(self):
        """Run data integrity checks.

        Returns:
            list[str]: Human-readable issues. An empty list means the data passed.
        """
        issues = []
        counts = Counter(entry.get("name") for entry in self.data["stations"])
        for name, count in counts.items():
            if count > 1:
                issues.append(f"Duplicate station entry: '{name}'")

        present_lines = set(self.lines())
        for required in REQUIRED_MAIN_LINES:
            if required not in present_lines:
                issues.append(f"Main line '{required}' is not covered by the dataset")

        connection_keys = set()
        connected_stations = set()
        for conn in self.data["connections"]:
            src = conn.get("source")
            dst = conn.get("dest")
            line = conn.get("line")
            connection_keys.add((src, dst, line))
            connected_stations.add(src)
            connected_stations.add(dst)
            if src == dst:
                issues.append(f"Self-loop connection at '{src}' on {line}")
            distance = conn.get("distance")
            try:
                self._validate_distance(distance)
            except ValueError as exc:
                issues.append(f"Invalid distance for {src} -> {dst} ({line}): {exc}")

        for src, dst, line in sorted(connection_keys, key=lambda k: tuple(str(x) for x in k)):
            if (dst, src, line) not in connection_keys:
                issues.append(f"Missing reverse connection: {dst} -> {src} ({line})")

        for name in self.station_names():
            if name not in connected_stations:
                issues.append(f"Station '{name}' has no connections")
        return issues
