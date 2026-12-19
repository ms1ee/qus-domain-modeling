"""Subway network data management.

``SubwayNetwork`` owns the raw dataset, assigns integer numbers to stations,
builds the weighted graph, provides name resolution, data update operations
and integrity checks.
"""

import copy
from collections import deque

from data_loader import DATA_FILE_PATH, load_subway_data
from models import Edge, Graph

# Main lines that must be represented in the dataset.
MAIN_LINES = [
    "Line 1", "Line 2", "Line 4", "Line 5", "Line 6", "Line 8", "Line 10",
    "Line 13", "Line 14", "Line 15", "Changping Line", "Yizhuang Line",
    "Fangshan Line", "Airport Line",
]
MIN_STATIONS_PER_MAIN_LINE = 2
MAX_REASONABLE_DISTANCE_M = 15000


def _validate_structure(data):
    """Validate the basic structure of the dataset dictionary."""
    if not isinstance(data, dict):
        raise ValueError("Subway data must be a dictionary")
    stations = data.get("stations")
    connections = data.get("connections")
    if not isinstance(stations, list) or not isinstance(connections, list):
        raise ValueError("Subway data must contain 'stations' and 'connections' lists")
    for st in stations:
        if not isinstance(st, dict) or not isinstance(st.get("name"), str):
            raise ValueError(f"Invalid station entry: {st!r}")
    for conn in connections:
        if not isinstance(conn, dict):
            raise ValueError(f"Invalid connection entry: {conn!r}")
        for key in ("source", "dest", "distance", "line"):
            if key not in conn:
                raise ValueError(f"Connection {conn!r} is missing '{key}'")


class SubwayNetwork:
    """Subway network model with station numbering and graph construction.

    Attributes:
        data: Deep copy of the raw dataset (modified by update operations).
        graph: Graph instance built from the dataset.
        station_to_number: dict mapping station name to station number.
        number_to_station: dict mapping station number to station name.
    """

    def __init__(self, data):
        _validate_structure(data)
        self.data = copy.deepcopy(data)
        self.graph = Graph()
        self.station_to_number = {}
        self.number_to_station = {}
        self._build()

    @classmethod
    def from_file(cls, path=DATA_FILE_PATH):
        """Create a network from a subway JSON file."""
        return cls(load_subway_data(path))

    # ----- construction ---------------------------------------------------
    def _build(self):
        """(Re)build the graph and station mappings from ``self.data``."""
        self.graph = Graph()
        self.station_to_number = {}
        self.number_to_station = {}

        for st in self.data["stations"]:
            name = st["name"]
            self._ensure_station(name)
            for line in st.get("lines", []):
                self._attach_line(name, line)

        for conn in self.data["connections"]:
            src_name = conn["source"]
            dst_name = conn["dest"]
            line = conn["line"]
            src = self._ensure_station(src_name)
            dst = self._ensure_station(dst_name)
            self._attach_line(src_name, line)
            self._attach_line(dst_name, line)
            self.graph.add_edge(Edge(src, dst, int(conn["distance"]), line))

    def _ensure_station(self, name):
        """Assign a number to a station name if needed and return the number."""
        if name not in self.station_to_number:
            number = len(self.station_to_number)
            self.station_to_number[name] = number
            self.number_to_station[number] = name
            self.graph.add_vertex(number)
        if name not in self.graph.station_lines:
            self.graph.set_station_lines(name, [])
        return self.station_to_number[name]

    def _attach_line(self, name, line):
        """Record that a station is served by a line."""
        lines = self.graph.station_lines[name]
        if line not in lines:
            lines.append(line)

    # ----- queries --------------------------------------------------------
    def station_names(self):
        """Return all station names, sorted."""
        return sorted(self.station_to_number)

    def has_station(self, name):
        """Return True if the exact station name exists."""
        return name in self.station_to_number

    def resolve_station(self, name):
        """Resolve user input to an official station name.

        Whitespace is normalised and matching is case-insensitive.

        Returns:
            str or None: The official station name, or None if not found.
        """
        if name is None:
            return None
        cleaned = " ".join(str(name).split())
        if cleaned in self.station_to_number:
            return cleaned
        lowered = cleaned.lower()
        matches = [n for n in self.station_to_number if n.lower() == lowered]
        return matches[0] if len(matches) == 1 else None

    def number_of(self, name):
        """Return the station number of an official station name."""
        return self.station_to_number[name]

    def name_of(self, number):
        """Return the official station name of a station number."""
        return self.number_to_station[number]

    def lines_of(self, name):
        """Return the lines serving a station."""
        return self.graph.get_station_lines(name)

    def transfer_stations(self):
        """Return the sorted names of stations served by more than one line."""
        return sorted(n for n in self.station_to_number if len(self.lines_of(n)) > 1)

    def all_lines(self):
        """Return the sorted list of all line names in the network."""
        lines = set()
        for station_lines in self.graph.station_lines.values():
            lines.update(station_lines)
        return sorted(lines)

    # ----- updates --------------------------------------------------------
    def _require_station(self, name):
        resolved = self.resolve_station(name)
        if resolved is None:
            raise ValueError(f"Station '{name}' does not exist")
        return resolved

    def _find_station_entry(self, name):
        for st in self.data["stations"]:
            if st["name"] == name:
                return st
        return None

    def add_line(self, line_name, station_names, distances):
        """Add a new line to the network.

        Args:
            line_name: Name of the new line (must not already exist).
            station_names: Ordered list of station names on the line. Unknown
                names create new stations.
            distances: Distances in meters between consecutive stations
                (length must be len(station_names) - 1).

        Raises:
            ValueError: On invalid or conflicting input.
        """
        line_name = (line_name or "").strip()
        if not line_name:
            raise ValueError("Line name must not be empty")
        if line_name in self.all_lines():
            raise ValueError(f"Line '{line_name}' already exists")
        if len(station_names) < 2:
            raise ValueError("A line needs at least two stations")
        if len(distances) != len(station_names) - 1:
            raise ValueError("Number of distances must equal number of stations minus one")

        for name in station_names:
            if self._find_station_entry(name) is None:
                self.data["stations"].append({"name": name, "lines": []})
        for i, distance in enumerate(distances):
            if int(distance) <= 0:
                raise ValueError("Distances must be positive")
            self.data["connections"].append({
                "source": station_names[i],
                "dest": station_names[i + 1],
                "distance": int(distance),
                "line": line_name,
            })
        self._build()

    def modify_station(self, name, new_name=None, lines=None):
        """Modify station information.

        Args:
            name: Current station name (case-insensitive).
            new_name: Optional new official name (renames connections too).
            lines: Optional replacement list of lines for the station entry.

        Raises:
            ValueError: If the station does not exist or the new name is taken.
        """
        current = self._require_station(name)
        entry = self._find_station_entry(current)
        if entry is None:
            entry = {"name": current, "lines": []}
            self.data["stations"].append(entry)

        if lines is not None:
            entry["lines"] = list(lines)

        if new_name:
            new_name = " ".join(new_name.split())
            if new_name != current:
                if self.has_station(new_name):
                    raise ValueError(f"Station '{new_name}' already exists")
                entry["name"] = new_name
                for conn in self.data["connections"]:
                    if conn["source"] == current:
                        conn["source"] = new_name
                    if conn["dest"] == current:
                        conn["dest"] = new_name
        self._build()

    def update_distance(self, name_a, name_b, distance):
        """Update the distance between two directly connected stations.

        Raises:
            ValueError: If the stations are not directly connected or the
                distance is not positive.
        """
        a = self._require_station(name_a)
        b = self._require_station(name_b)
        if int(distance) <= 0:
            raise ValueError("Distance must be positive")
        pair = {a, b}
        found = False
        for conn in self.data["connections"]:
            if {conn["source"], conn["dest"]} == pair:
                conn["distance"] = int(distance)
                found = True
        if not found:
            raise ValueError(f"No direct connection between '{a}' and '{b}'")
        self._build()

    # ----- integrity checks -----------------------------------------------
    def check_integrity(self):
        """Run data integrity checks.

        Checks:
            * coverage of main lines (each has enough stations),
            * stations without any line,
            * connection validity (known stations, no self-loops, positive
              and plausible distances, no duplicates, line membership),
            * connectivity of the whole network.

        Returns:
            list[str]: Human-readable issue descriptions (empty if healthy).
        """
        issues = []
        listed_names = {st["name"] for st in self.data["stations"]}

        # Coverage of main lines.
        for line in MAIN_LINES:
            count = sum(1 for n in self.station_to_number if line in self.lines_of(n))
            if count == 0:
                issues.append(f"Main line '{line}' has no stations in the dataset")
            elif count < MIN_STATIONS_PER_MAIN_LINE:
                issues.append(f"Main line '{line}' has only {count} station(s)")

        # Stations without lines.
        for name in self.station_names():
            if not self.lines_of(name):
                issues.append(f"Station '{name}' is not served by any line")

        # Connection integrity and distance accuracy.
        seen = set()
        for conn in self.data["connections"]:
            src, dst, distance, line = conn["source"], conn["dest"], conn["distance"], conn["line"]
            label = f"{src} - {dst} ({line})"
            for name in (src, dst):
                if name not in listed_names:
                    issues.append(f"Connection {label} references unlisted station '{name}'")
            if src == dst:
                issues.append(f"Connection {label} is a self-loop")
            if isinstance(distance, bool) or not isinstance(distance, int) or distance <= 0:
                issues.append(f"Connection {label} has invalid distance {distance!r}")
            elif distance > MAX_REASONABLE_DISTANCE_M:
                issues.append(f"Connection {label} has suspicious distance {distance} m")
            key = (tuple(sorted((src, dst))), line)
            if key in seen:
                issues.append(f"Duplicate connection {label}")
            seen.add(key)
            for name in (src, dst):
                if src in self.station_to_number and line not in self.lines_of(name):
                    issues.append(f"Station '{name}' is not listed on line '{line}'")

        # Connectivity.
        if self.graph.num_vertices() > 0:
            start = next(iter(self.graph.vertices()))
            visited = {start}
            queue = deque([start])
            while queue:
                u = queue.popleft()
                for edge in self.graph.adj(u):
                    if edge.dest not in visited:
                        visited.add(edge.dest)
                        queue.append(edge.dest)
            for number in self.graph.vertices():
                if number not in visited:
                    issues.append(f"Station '{self.name_of(number)}' is disconnected from the network")

        return issues
