"""Subway network management.

``SubwayNetwork`` builds the weighted undirected graph from the dataset,
maintains the station registry (names <-> numbers), provides station name
standardization, data integrity checks and data update operations.
"""

from collections import deque

from data_loader import load_subway_data
from models import Edge, Graph

# Lines the network is expected to cover (Section 4.1 of the PRD).
EXPECTED_LINES = (
    "Line 1", "Line 2", "Line 4", "Line 5", "Line 6", "Line 8", "Line 10",
    "Line 13", "Line 14", "Line 15", "Changping Line", "Yizhuang Line",
    "Fangshan Line", "Airport Line",
)

# Representative stations of main lines used by the coverage check.
REPRESENTATIVE_STATIONS = {
    "Line 1": ("苹果园", "西单", "天安门东", "四惠东"),
    "Line 2": ("西直门", "建国门", "东直门", "崇文门"),
    "Line 4": ("安河桥北", "北京南站"),
    "Line 5": ("天通苑北", "东单", "宋家庄"),
    "Line 6": ("草房", "海淀五路居"),
    "Line 8": ("南锣鼓巷", "鼓楼大街"),
    "Line 10": ("国贸", "农业展览馆"),
    "Line 13": ("立水桥", "西直门"),
}

MIN_REASONABLE_DISTANCE_M = 100
MAX_REASONABLE_DISTANCE_M = 15000


class SubwayNetwork:
    """In-memory model of the Beijing Subway network.

    Attributes:
        station_to_number: dict station name -> station number.
        number_to_station: dict station number -> station name.
        graph: The ``Graph`` instance holding edges and station lines.
        line_stations: dict line name -> set of station names on that line.
    """

    def __init__(self, data=None):
        if data is None:
            data = load_subway_data()
        self.station_to_number = {}
        self.number_to_station = {}
        self.graph = Graph()
        self.line_stations = {}
        self._undeclared = []  # station names used by connections but not listed in stations
        self._build(data)

    # ------------------------------------------------------------------
    # construction
    # ------------------------------------------------------------------
    def _build(self, data):
        for record in data.get("stations", []):
            self._register_station(record["name"], record.get("lines", []))
        for record in data.get("connections", []):
            source = str(record["source"]).strip()
            dest = str(record["dest"]).strip()
            line = str(record["line"]).strip()
            distance = int(record["distance"])
            for name in (source, dest):
                if name not in self.station_to_number:
                    self._undeclared.append(name)
                    self._register_station(name, [])
            self._add_edge(source, dest, distance, line)

    def _register_station(self, name, lines):
        """Ensure a station exists, attach the given lines, and return its number."""
        name = str(name).strip()
        if not name:
            raise ValueError("Station name must not be empty")
        if name not in self.station_to_number:
            number = len(self.station_to_number)
            self.station_to_number[name] = number
            self.number_to_station[number] = name
            self.graph.add_vertex(number)
            self.graph.set_station_lines(name, [])
        for line in lines:
            self._attach_line(name, str(line).strip())
        return self.station_to_number[name]

    def _attach_line(self, name, line):
        """Associate a station with a line in both the graph and the line index."""
        if not line:
            return
        current = self.graph.station_lines[name]
        if line not in current:
            current.append(line)
        self.line_stations.setdefault(line, set()).add(name)

    def _add_edge(self, source_name, dest_name, distance, line):
        """Add an undirected track segment between two registered stations."""
        source = self.station_to_number[source_name]
        dest = self.station_to_number[dest_name]
        self.graph.add_edge(Edge(source, dest, distance, line))
        members = self.line_stations.setdefault(line, set())
        members.add(source_name)
        members.add(dest_name)

    # ------------------------------------------------------------------
    # lookups and standardization
    # ------------------------------------------------------------------
    def standardize_name(self, raw_name):
        """Map user input to an official station name.

        Matching is tried in order: exact name, case- and space-insensitive
        name, and finally the name with a trailing "站" removed.

        Returns:
            The official station name, or None if no station matches.
        """
        if raw_name is None:
            return None
        text = str(raw_name).strip()
        if not text:
            return None
        if text in self.station_to_number:
            return text
        key = _normalize(text)
        for name in self.station_to_number:
            if _normalize(name) == key:
                return name
        if text.endswith("站"):
            trimmed = text[:-1].strip()
            if trimmed in self.station_to_number:
                return trimmed
        return None

    def has_station(self, name):
        """Return True if the official station name exists."""
        return name in self.station_to_number

    def number_of(self, name):
        """Return the station number for an official station name."""
        return self.station_to_number[name]

    def name_of(self, number):
        """Return the official station name for a station number."""
        return self.number_to_station[number]

    def lines_of(self, name):
        """Return the lines serving a station."""
        return self.graph.get_station_lines(name)

    def all_lines(self):
        """Return the sorted list of line names in the network."""
        return sorted(self.line_stations.keys())

    def station_names(self):
        """Return all station names ordered by station number."""
        return [self.number_to_station[n] for n in sorted(self.number_to_station)]

    def _require_station(self, raw_name):
        name = self.standardize_name(raw_name)
        if name is None:
            raise KeyError(f"Station '{raw_name}' does not exist")
        return name

    # ------------------------------------------------------------------
    # data update operations
    # ------------------------------------------------------------------
    def add_line(self, line_name, station_names, distances):
        """Add a new line described by an ordered station list.

        Unknown stations are created; existing stations gain the new line.

        Args:
            line_name: Name of the new line (must not exist yet).
            station_names: Ordered list of at least two station names.
            distances: Distances in meters between consecutive stations
                (length must be ``len(station_names) - 1``).

        Raises:
            ValueError: If the input is inconsistent.
        """
        line_name = str(line_name).strip()
        if not line_name:
            raise ValueError("Line name must not be empty")
        if line_name in self.line_stations:
            raise ValueError(f"Line '{line_name}' already exists")
        names = []
        for raw in station_names:
            official = self.standardize_name(raw)
            names.append(official if official is not None else str(raw).strip())
        if len(names) < 2:
            raise ValueError("A line needs at least two stations")
        if len(set(names)) != len(names):
            raise ValueError("A line cannot contain duplicate stations")
        if len(distances) != len(names) - 1:
            raise ValueError("Number of distances must be one less than number of stations")
        distance_values = []
        for value in distances:
            distance = int(value)
            if distance <= 0:
                raise ValueError("Distances must be positive")
            distance_values.append(distance)
        for name in names:
            self._register_station(name, [line_name])
        for index, distance in enumerate(distance_values):
            self._add_edge(names[index], names[index + 1], distance, line_name)

    def modify_station(self, name, new_name=None, lines=None):
        """Rename a station and/or replace its line list.

        Returns:
            The (possibly new) official name of the station.

        Raises:
            KeyError: If the station does not exist.
            ValueError: If the new name is empty or already used.
        """
        old = self._require_station(name)
        final = old
        if new_name is not None:
            new = str(new_name).strip()
            if not new:
                raise ValueError("New station name must not be empty")
            if new != old:
                if self.standardize_name(new) is not None:
                    raise ValueError(f"Station '{new}' already exists")
                number = self.station_to_number.pop(old)
                self.station_to_number[new] = number
                self.number_to_station[number] = new
                self.graph.station_lines[new] = self.graph.station_lines.pop(old)
                for members in self.line_stations.values():
                    if old in members:
                        members.discard(old)
                        members.add(new)
                final = new
        if lines is not None:
            new_lines = []
            for line in lines:
                cleaned = str(line).strip()
                if cleaned and cleaned not in new_lines:
                    new_lines.append(cleaned)
            old_lines = list(self.graph.station_lines[final])
            self.graph.station_lines[final] = new_lines
            for line in old_lines:
                if line not in new_lines:
                    members = self.line_stations.get(line)
                    if members is not None:
                        members.discard(final)
                        if not members:
                            del self.line_stations[line]
            for line in new_lines:
                self.line_stations.setdefault(line, set()).add(final)
        return final

    def update_distance(self, name_a, name_b, distance, line=None):
        """Update the distance of the track segment(s) between two stations.

        Args:
            name_a, name_b: Station names (standardized automatically).
            distance: New distance in meters (positive integer).
            line: Optional line name to restrict the update to one line.

        Returns:
            Number of edges updated.

        Raises:
            KeyError: If a station does not exist.
            ValueError: If the distance is not positive.
        """
        a = self._require_station(name_a)
        b = self._require_station(name_b)
        value = int(distance)
        if value <= 0:
            raise ValueError("Distance must be positive")
        na = self.number_of(a)
        nb = self.number_of(b)
        count = 0
        for edge in self.graph.adj(na):
            if edge.other_end(na) == nb and (line is None or edge.line == line):
                edge.distance = value
                count += 1
        return count

    def to_dict(self):
        """Export the current network in the dataset JSON structure."""
        stations = []
        for name in self.station_names():
            stations.append({"name": name, "lines": self.lines_of(name)})
        connections = []
        for edge in self.graph.edges():
            connections.append({
                "source": self.name_of(edge.source),
                "dest": self.name_of(edge.dest),
                "distance": edge.distance,
                "line": edge.line,
            })
        return {"stations": stations, "connections": connections}

    # ------------------------------------------------------------------
    # integrity checks
    # ------------------------------------------------------------------
    def check_integrity(self):
        """Run data integrity checks.

        Checks performed:
            * coverage of expected lines and representative stations;
            * connection consistency (undeclared stations, self loops,
              duplicates, line membership);
            * distance plausibility;
            * isolated stations and overall connectivity.

        Returns:
            list[str] of human-readable issues; an empty list means no issues.
        """
        issues = []

        # Coverage
        for line in EXPECTED_LINES:
            if line not in self.line_stations:
                issues.append(f"[coverage] expected line '{line}' has no stations in the data")
        for line, names in REPRESENTATIVE_STATIONS.items():
            for name in names:
                if name not in self.station_to_number:
                    issues.append(f"[coverage] representative station '{name}' of {line} is missing")

        # Connection consistency
        for name in dict.fromkeys(self._undeclared):
            issues.append(f"[connection] station '{name}' is used by a connection but not declared in stations")

        seen = set()
        for edge in self.graph.edges():
            source_name = self.name_of(edge.source)
            dest_name = self.name_of(edge.dest)
            if edge.source == edge.dest:
                issues.append(f"[connection] self loop at station '{source_name}' on {edge.line}")
            if edge.distance <= 0:
                issues.append(f"[distance] non-positive distance between '{source_name}' and '{dest_name}'")
            elif not (MIN_REASONABLE_DISTANCE_M <= edge.distance <= MAX_REASONABLE_DISTANCE_M):
                issues.append(
                    f"[distance] suspicious distance {edge.distance} m between "
                    f"'{source_name}' and '{dest_name}' on {edge.line}"
                )
            for station in (source_name, dest_name):
                if edge.line not in self.graph.station_lines.get(station, []):
                    issues.append(
                        f"[connection] station '{station}' does not list line '{edge.line}' in its lines"
                    )
            key = (min(source_name, dest_name), max(source_name, dest_name), edge.line)
            if key in seen:
                issues.append(
                    f"[connection] duplicate connection between '{source_name}' and '{dest_name}' on {edge.line}"
                )
            seen.add(key)

        # Isolated stations and connectivity
        vertices = self.graph.vertices()
        for vertex in vertices:
            if not self.graph.adj(vertex):
                issues.append(f"[connectivity] station '{self.name_of(vertex)}' has no connections")
        if vertices:
            reached = {vertices[0]}
            queue = deque([vertices[0]])
            while queue:
                node = queue.popleft()
                for edge in self.graph.adj(node):
                    other = edge.other_end(node)
                    if other not in reached:
                        reached.add(other)
                        queue.append(other)
            for vertex in vertices:
                if vertex not in reached:
                    issues.append(
                        f"[connectivity] station '{self.name_of(vertex)}' is not connected to the main network"
                    )
        return issues


def _normalize(text):
    """Normalize a station name for loose comparison."""
    return "".join(text.split()).casefold()
