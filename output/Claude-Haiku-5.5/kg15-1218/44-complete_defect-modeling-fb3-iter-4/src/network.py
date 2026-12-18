"""Subway network management.

Holds the station registry, line definitions and connections, builds the
weighted graph used by the path calculation, and provides data management
operations (adding lines, modifying stations, updating distances) and the
data integrity check.
"""

from collections import defaultdict, deque

from data_loader import DATA_FILE_PATH, load_subway_data
from models import DataIntegrityReport, Edge, Graph, Line, Station

# Representative stations of main lines that must be present in the dataset.
REPRESENTATIVE_STATIONS = {
    "Line 1": "Pingguoyuan",
    "Line 2": "Xizhimen",
    "Line 4": "Beijing South Railway Station",
    "Line 5": "Songjiazhuang",
}

# Plausible bounds for an inter-station distance in meters.
MIN_PLAUSIBLE_DISTANCE = 100
MAX_PLAUSIBLE_DISTANCE = 10000


def _normalize_name(name):
    """Collapse internal whitespace and strip surrounding spaces."""
    return " ".join(str(name).split())


class SubwayNetwork:
    """The Beijing Subway network: stations, lines, connections and graph.

    Attributes:
        stations: dict station name -> ``Station``.
        station_to_number: dict station name -> station number.
        number_to_station: dict station number -> station name.
        station_lines: dict station name -> list of line names.
        lines: dict line name -> ``Line``.
        connections: list of dicts with keys source, dest, distance, line.
        graph: the ``Graph`` built from the connections.
    """

    def __init__(self, data=None, data_source=None, name="Beijing Subway", version="1.0"):
        """Build the network.

        Args:
            data: Optional pre-loaded dataset dict. If None, the file at
                ``data_source`` (default ``DATA_FILE_PATH``) is loaded.
            data_source: Path of the dataset file.
            name: Network name.
            version: Dataset version string.
        """
        self.name = name
        self.data_source = data_source if data_source is not None else DATA_FILE_PATH
        self.version = version
        self.stations = {}
        self.station_to_number = {}
        self.number_to_station = {}
        self.station_lines = {}
        self.lines = {}
        self.connections = []
        self.graph = Graph()
        if data is None:
            data = load_subway_data(self.data_source)
        self._load(data)

    # ------------------------------------------------------------------
    # Loading and graph construction
    # ------------------------------------------------------------------
    def _load(self, data):
        """Populate the network from the dataset dictionary."""
        for entry in data.get("stations", []):
            self._add_station(entry["name"], entry.get("lines", []))
        for conn in data.get("connections", []):
            self.connections.append(
                self._make_connection(conn["source"], conn["dest"], conn["distance"], conn["line"])
            )
        self._rebuild_graph()

    @staticmethod
    def _make_connection(source, dest, distance, line):
        """Create a connection record dict."""
        return {
            "source": _normalize_name(source),
            "dest": _normalize_name(dest),
            "distance": distance,
            "line": line,
        }

    def _register_line(self, line_name):
        """Ensure a line exists in the line registry."""
        if line_name not in self.lines:
            self.lines[line_name] = Line(name=line_name, code=line_name.replace(" ", ""))

    def _add_station(self, name, lines):
        """Add a station (if new) and attach the given lines to it."""
        name = _normalize_name(name)
        if name not in self.station_to_number:
            number = len(self.station_to_number)
            self.station_to_number[name] = number
            self.number_to_station[number] = name
            self.station_lines[name] = []
            self.stations[name] = Station(name=name, number=number, is_transfer=False)
        for line in lines:
            if line not in self.station_lines[name]:
                self.station_lines[name].append(line)
            self._register_line(line)
        self.stations[name].is_transfer = len(self.station_lines[name]) > 1

    def _rebuild_graph(self):
        """Rebuild the weighted graph from stations and connections."""
        graph = Graph()
        for number in sorted(self.number_to_station):
            name = self.number_to_station[number]
            graph.add_vertex(number)
            graph.set_station_lines(name, self.station_lines[name])
        for conn in self.connections:
            source = self.station_to_number.get(conn["source"])
            dest = self.station_to_number.get(conn["dest"])
            if source is None or dest is None:
                continue
            graph.add_edge(Edge(source, dest, conn["distance"], conn["line"]))
        self.graph = graph

    # ------------------------------------------------------------------
    # Lookup helpers
    # ------------------------------------------------------------------
    def get_station_number(self, name):
        """Return the number of a station, or None if it does not exist."""
        return self.station_to_number.get(name)

    def get_station_name(self, number):
        """Return the name of a station number."""
        return self.number_to_station[number]

    def standardize_station_name(self, raw_name):
        """Map user input to the official station name.

        Matching is whitespace-normalised and case-insensitive.

        Returns:
            str or None: The official name, or None if no station matches.
        """
        normalized = _normalize_name(raw_name)
        if not normalized:
            return None
        if normalized in self.station_to_number:
            return normalized
        folded = normalized.casefold()
        for name in self.station_to_number:
            if name.casefold() == folded:
                return name
        return None

    def standardize_line_name(self, raw_name):
        """Map user input to the official line name (case-insensitive)."""
        normalized = _normalize_name(raw_name)
        if normalized in self.lines:
            return normalized
        folded = normalized.casefold()
        for name in self.lines:
            if name.casefold() == folded:
                return name
        return None

    def line_names(self):
        """Return the sorted list of line names."""
        return sorted(self.lines)

    def transfer_stations(self):
        """Return the names of all multi-line interchange stations."""
        return [name for name in self.station_to_number if len(self.station_lines[name]) > 1]

    def line_stations(self, line_name):
        """Return the station names of a line in travel order.

        The order is obtained by a breadth-first walk starting from an end
        station of the line.
        """
        adjacency = defaultdict(set)
        members = set()
        for conn in self.connections:
            if conn["line"] != line_name:
                continue
            adjacency[conn["source"]].add(conn["dest"])
            adjacency[conn["dest"]].add(conn["source"])
            members.add(conn["source"])
            members.add(conn["dest"])
        if not members:
            return []

        endpoints = sorted(
            (name for name in members if len(adjacency[name]) <= 1),
            key=lambda n: self.station_to_number.get(n, 0),
        )
        start = endpoints[0] if endpoints else min(members, key=lambda n: self.station_to_number.get(n, 0))

        order = []
        visited = {start}
        queue = deque([start])
        while queue:
            current = queue.popleft()
            order.append(current)
            for neighbour in sorted(adjacency[current], key=lambda n: self.station_to_number.get(n, 0)):
                if neighbour not in visited:
                    visited.add(neighbour)
                    queue.append(neighbour)
        for name in sorted(members - visited, key=lambda n: self.station_to_number.get(n, 0)):
            order.append(name)
        return order

    # ------------------------------------------------------------------
    # Data management
    # ------------------------------------------------------------------
    @staticmethod
    def _validate_distance(distance):
        """Raise ValueError unless distance is a positive number."""
        if isinstance(distance, bool) or not isinstance(distance, (int, float)) or distance <= 0:
            raise ValueError(f"distance must be a positive number of meters, got {distance!r}")

    def add_line(self, line_name, station_names, distances):
        """Add a new line as a chain of stations.

        Args:
            line_name: Name of the new line (must not already exist).
            station_names: Ordered station names of the line. Unknown names are
                added as new stations.
            distances: Distances in meters between consecutive stations.

        Raises:
            ValueError: On invalid input.
        """
        line_name = _normalize_name(line_name)
        if not line_name:
            raise ValueError("line name must not be empty")
        if line_name in self.lines:
            raise ValueError(f"line '{line_name}' already exists")
        names = [_normalize_name(n) for n in station_names]
        if len(names) < 2:
            raise ValueError("a line needs at least two stations")
        if len(distances) != len(names) - 1:
            raise ValueError("number of distances must be one less than number of stations")
        for a, b in zip(names, names[1:]):
            if a == b:
                raise ValueError(f"consecutive stations must differ: '{a}'")
        for distance in distances:
            self._validate_distance(distance)

        for name in names:
            self._add_station(name, [line_name])
        for a, b, distance in zip(names, names[1:], distances):
            self.connections.append(self._make_connection(a, b, distance, line_name))
        self._register_line(line_name)
        self._rebuild_graph()

    def modify_station(self, old_name, new_name=None, lines=None):
        """Rename a station and/or replace the lines it is served by.

        Raises:
            ValueError: If the station does not exist or the new name is taken.
        """
        old_name = _normalize_name(old_name)
        if old_name not in self.station_to_number:
            raise ValueError(f"station '{old_name}' does not exist")
        name = _normalize_name(new_name) if new_name else old_name
        if name != old_name:
            if name in self.station_to_number:
                raise ValueError(f"station '{name}' already exists")
            number = self.station_to_number.pop(old_name)
            self.station_to_number[name] = number
            self.number_to_station[number] = name
            self.station_lines[name] = self.station_lines.pop(old_name)
            self.stations.pop(old_name)
            self.stations[name] = Station(name=name, number=number, is_transfer=False)
            for conn in self.connections:
                if conn["source"] == old_name:
                    conn["source"] = name
                if conn["dest"] == old_name:
                    conn["dest"] = name
        if lines is not None:
            new_lines = []
            for line in lines:
                if line not in new_lines:
                    new_lines.append(line)
                    self._register_line(line)
            self.station_lines[name] = new_lines
        self.stations[name].is_transfer = len(self.station_lines[name]) > 1
        self._rebuild_graph()

    def update_distance(self, source, dest, distance, line=None):
        """Update the distance of the connection(s) between two stations.

        Returns:
            int: Number of connections updated.

        Raises:
            ValueError: If no matching connection exists or distance is invalid.
        """
        self._validate_distance(distance)
        source = _normalize_name(source)
        dest = _normalize_name(dest)
        matched = 0
        for conn in self.connections:
            same_pair = {conn["source"], conn["dest"]} == {source, dest}
            if same_pair and (line is None or conn["line"] == line):
                conn["distance"] = distance
                matched += 1
        if matched == 0:
            raise ValueError(f"no connection found between '{source}' and '{dest}'")
        self._rebuild_graph()
        return matched

    # ------------------------------------------------------------------
    # Integrity check
    # ------------------------------------------------------------------
    def check_integrity(self):
        """Run the data integrity checks.

        Checks performed:
          * coverage of representative stations of main lines;
          * referential integrity of connections;
          * consistency between connection lines and station line lists;
          * distance validity and plausibility, duplicate connections;
          * connectivity of the whole network.

        Returns:
            DataIntegrityReport: ``passed`` is True when no issues were found.
        """
        issues = []

        # Coverage of main lines.
        for line_name, station in REPRESENTATIVE_STATIONS.items():
            if line_name not in self.lines:
                issues.append(f"Main line '{line_name}' is missing from the network")
            if station not in self.station_to_number:
                issues.append(f"Representative station '{station}' of {line_name} is missing")

        # Connection integrity and distance accuracy.
        seen = set()
        for index, conn in enumerate(self.connections):
            source, dest, line = conn["source"], conn["dest"], conn["line"]
            label = f"connection #{index} ({source} - {dest}, {line})"
            for endpoint in (source, dest):
                if endpoint not in self.station_to_number:
                    issues.append(f"{label}: unknown station '{endpoint}'")
                elif line not in self.station_lines.get(endpoint, []):
                    issues.append(f"{label}: station '{endpoint}' is not registered on line '{line}'")
            if source == dest:
                issues.append(f"{label}: station is connected to itself")
            distance = conn["distance"]
            if isinstance(distance, bool) or not isinstance(distance, (int, float)):
                issues.append(f"{label}: distance is not a number")
            elif distance <= 0:
                issues.append(f"{label}: distance {distance} m must be positive")
            elif distance < MIN_PLAUSIBLE_DISTANCE or distance > MAX_PLAUSIBLE_DISTANCE:
                issues.append(f"{label}: distance {distance} m is outside the plausible range")
            key = (frozenset((source, dest)), line)
            if key in seen:
                issues.append(f"{label}: duplicate connection")
            seen.add(key)

        # Connectivity of the graph.
        if self.graph.vertex_count > 0:
            start = min(self.graph.vertices())
            visited = {start}
            queue = deque([start])
            while queue:
                current = queue.popleft()
                for edge in self.graph.adjacent(current):
                    if edge.dest not in visited:
                        visited.add(edge.dest)
                        queue.append(edge.dest)
            unreachable = [self.number_to_station[n] for n in self.number_to_station if n not in visited]
            if unreachable:
                sample = ", ".join(sorted(unreachable)[:5])
                issues.append(f"{len(unreachable)} station(s) are not connected to the network: {sample}")

        return DataIntegrityReport(passed=not issues, issues=issues)
