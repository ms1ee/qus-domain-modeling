"""Subway network management: station registry, line index, data updates and checks."""

from collections import deque

from data_loader import load_subway_data
from models import Edge, Graph

# Main lines expected to be covered by the data set (PRD section 4.1).
MAIN_LINES = (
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

# Distances outside this range (meters) are reported as suspicious by the integrity check.
MIN_REASONABLE_DISTANCE = 100
MAX_REASONABLE_DISTANCE = 10000


class SubwayNetwork:
    """Holds the subway graph together with name/number mappings and line indexes.

    Attributes:
        graph: the Graph instance (vertices are station numbers).
        station_to_number: dict station name -> station number.
        number_to_station: dict station number -> station name.
        line_stations: dict line name -> list of station names on that line.
        load_warnings: messages produced while loading inconsistent data.
    """

    def __init__(self, data=None):
        if data is None:
            data = load_subway_data()
        self.graph = Graph()
        self.station_to_number = {}
        self.number_to_station = {}
        self.line_stations = {}
        self.load_warnings = []
        self._next_number = 0
        self._load(data)

    # ------------------------------------------------------------------ loading
    def _load(self, data):
        for item in data.get("stations", []):
            self.add_station(item["name"], item.get("lines", []))
        for item in data.get("connections", []):
            source = str(item["source"]).strip()
            dest = str(item["dest"]).strip()
            for name in (source, dest):
                if name not in self.station_to_number:
                    self.load_warnings.append(
                        f"station '{name}' used in connections is missing from the station list"
                    )
                    self.add_station(name, [item["line"]])
            self.add_connection(source, dest, item["distance"], item["line"])

    def _index_station(self, line, name):
        names = self.line_stations.setdefault(line, [])
        if name not in names:
            names.append(name)

    def _rebuild_line_index(self):
        self.line_stations = {}
        for number in sorted(self.number_to_station):
            name = self.number_to_station[number]
            for line in self.graph.get_station_lines(name):
                self._index_station(line, name)

    # ------------------------------------------------------------ name helpers
    def standardize_name(self, name):
        """Map user input to an official station name, or return None if unknown.

        Matching order: exact name, case-insensitive name, name with or without the
        trailing Chinese character '站'.
        """
        if name is None:
            return None
        cleaned = " ".join(str(name).split())
        if not cleaned:
            return None
        if cleaned in self.station_to_number:
            return cleaned
        folded = cleaned.casefold()
        matches = [n for n in self.station_to_number if n.casefold() == folded]
        if len(matches) == 1:
            return matches[0]
        candidate = cleaned[:-1] if cleaned.endswith("站") else cleaned + "站"
        if candidate in self.station_to_number:
            return candidate
        return None

    def get_station_number(self, name):
        """Return the station number for a (standardized or raw) station name."""
        standard = self.standardize_name(name)
        if standard is None:
            raise KeyError(f"station '{name}' does not exist")
        return self.station_to_number[standard]

    def normalize_line(self, line):
        """Return the canonical name of a line, or None if the line is unknown."""
        if line is None:
            return None
        cleaned = " ".join(str(line).split())
        if cleaned in self.line_stations:
            return cleaned
        folded = cleaned.casefold()
        for known in self.line_stations:
            if known.casefold() == folded:
                return known
        return None

    def station_names(self):
        return sorted(self.station_to_number)

    def line_names(self):
        return sorted(self.line_stations)

    # ----------------------------------------------------------- modification
    def add_station(self, name, lines=()):
        """Add a station (or merge new lines into an existing station). Returns its number."""
        name = str(name).strip()
        if not name:
            raise ValueError("station name must not be empty")
        lines = [str(line).strip() for line in lines if str(line).strip()]

        if name in self.station_to_number:
            number = self.station_to_number[name]
            current = self.graph.get_station_lines(name)
            self.graph.set_station_lines(name, current + [l for l in lines if l not in current])
        else:
            number = self._next_number
            self._next_number += 1
            self.station_to_number[name] = number
            self.number_to_station[number] = name
            self.graph.add_vertex(number)
            self.graph.set_station_lines(name, lines)

        for line in self.graph.get_station_lines(name):
            self._index_station(line, name)
        return number

    def add_connection(self, source, dest, distance, line):
        """Add a bidirectional connection between two existing stations."""
        source = str(source).strip()
        dest = str(dest).strip()
        line = str(line).strip()
        if source not in self.station_to_number:
            raise KeyError(f"station '{source}' does not exist")
        if dest not in self.station_to_number:
            raise KeyError(f"station '{dest}' does not exist")
        if source == dest:
            raise ValueError("a station cannot be connected to itself")
        if not line:
            raise ValueError("line name must not be empty")
        if isinstance(distance, bool) or not isinstance(distance, (int, float)) or distance <= 0:
            raise ValueError("distance must be a positive number of meters")

        u = self.station_to_number[source]
        v = self.station_to_number[dest]
        edge = Edge(u, v, int(distance), line)
        self.graph.add_edge(edge)

        for name in (source, dest):
            current = self.graph.get_station_lines(name)
            if line not in current:
                self.graph.set_station_lines(name, current + [line])
            self._index_station(line, name)
        return edge

    def add_line(self, line_name, stations, distances):
        """Add a new line given its ordered station names and consecutive distances (meters)."""
        line_name = str(line_name).strip()
        if not line_name:
            raise ValueError("line name must not be empty")
        if self.normalize_line(line_name) is not None:
            raise ValueError(f"line '{line_name}' already exists")
        if len(stations) < 2:
            raise ValueError("a line needs at least two stations")
        if len(distances) != len(stations) - 1:
            raise ValueError("number of distances must be one less than number of stations")

        for name in stations:
            self.add_station(name, [line_name])
        for index, distance in enumerate(distances):
            self.add_connection(stations[index], stations[index + 1], distance, line_name)

    def update_station(self, old_name, new_name=None, lines=None):
        """Rename a station and/or replace its line list. Returns the resulting name."""
        standard = self.standardize_name(old_name)
        if standard is None:
            raise KeyError(f"station '{old_name}' does not exist")
        number = self.station_to_number[standard]
        current = standard

        if new_name is not None and str(new_name).strip() and str(new_name).strip() != standard:
            new = str(new_name).strip()
            if new in self.station_to_number:
                raise ValueError(f"station '{new}' already exists")
            del self.station_to_number[standard]
            self.station_to_number[new] = number
            self.number_to_station[number] = new
            self.graph.station_lines[new] = self.graph.station_lines.pop(standard, [])
            for names in self.line_stations.values():
                for index, name in enumerate(names):
                    if name == standard:
                        names[index] = new
            current = new

        if lines is not None:
            cleaned = []
            for line in lines:
                line = str(line).strip()
                if line and line not in cleaned:
                    cleaned.append(line)
            self.graph.set_station_lines(current, cleaned)

        self._rebuild_line_index()
        return current

    def update_distance(self, source, dest, distance, line=None):
        """Update the distance between two adjacent stations. Returns the number of edges changed."""
        if isinstance(distance, bool) or not isinstance(distance, (int, float)) or distance <= 0:
            raise ValueError("distance must be a positive number of meters")
        u = self.get_station_number(source)
        v = self.get_station_number(dest)
        edges = self.graph.find_edges(u, v)
        if line is not None:
            edges = [e for e in edges if e.line == line]
        if not edges:
            raise KeyError("no connection exists between the given stations")
        for edge in edges:
            edge.distance = int(distance)
        return len(edges)

    # ----------------------------------------------------------- serialization
    def to_dict(self):
        """Return the current network in the same structure as subway_data.json."""
        stations = []
        for number in sorted(self.number_to_station):
            name = self.number_to_station[number]
            stations.append({"name": name, "lines": self.graph.get_station_lines(name)})
        connections = []
        for edge in self.graph.edges():
            connections.append({
                "source": self.number_to_station[edge.source],
                "dest": self.number_to_station[edge.dest],
                "distance": edge.weight,
                "line": edge.line,
            })
        return {"stations": stations, "connections": connections}

    # ----------------------------------------------------------- integrity
    def check_integrity(self, required_lines=MAIN_LINES):
        """Run data integrity checks.

        Returns:
            (errors, warnings): two lists of human-readable messages.
        """
        errors = []
        warnings = list(self.load_warnings)

        # 1. Coverage of main lines.
        for line in required_lines:
            canonical = self.normalize_line(line)
            stations = self.line_stations.get(canonical, []) if canonical else []
            if not stations:
                warnings.append(f"main line '{line}' is not covered by the station data")
            elif len(stations) < 2:
                warnings.append(f"main line '{line}' has fewer than two stations")

        # 2. Connection integrity and distance accuracy.
        seen = set()
        pairs = set()
        for edge in self.graph.edges():
            a = self.number_to_station.get(edge.source)
            b = self.number_to_station.get(edge.dest)
            if a is None or b is None:
                errors.append("a connection references an unknown station number")
                continue
            label = f"{a} - {b} ({edge.line})"

            key = (min(edge.source, edge.dest), max(edge.source, edge.dest), edge.line)
            if key in seen:
                errors.append(f"duplicate connection {label}")
            seen.add(key)

            pair = (min(edge.source, edge.dest), max(edge.source, edge.dest))
            if pair in pairs:
                warnings.append(f"stations {a} and {b} are connected more than once")
            pairs.add(pair)

            if not self._is_directed_consistent(edge):
                errors.append(f"connection {label} is not bidirectional in the graph")

            for name in (a, b):
                if edge.line not in self.graph.get_station_lines(name):
                    errors.append(f"station '{name}' does not list line '{edge.line}'")

            if not isinstance(edge.weight, (int, float)) or edge.weight <= 0:
                errors.append(f"connection {label} has a non-positive distance")
            elif not (MIN_REASONABLE_DISTANCE <= edge.weight <= MAX_REASONABLE_DISTANCE):
                warnings.append(
                    f"connection {label} has a distance of {edge.weight} m, "
                    f"outside the expected range {MIN_REASONABLE_DISTANCE}-{MAX_REASONABLE_DISTANCE} m"
                )

        # 3. Isolated stations and connectivity.
        for number, name in sorted(self.number_to_station.items()):
            if not self.graph.adj(number):
                warnings.append(f"station '{name}' has no connections")

        components = self._count_components()
        if components > 1:
            warnings.append(f"the network consists of {components} disconnected components")

        return errors, warnings

    def _is_directed_consistent(self, edge):
        return (any(e is edge for e in self.graph.adj(edge.source))
                and any(e is edge for e in self.graph.adj(edge.dest)))

    def _count_components(self):
        visited = set()
        components = 0
        for start in self.graph.vertices():
            if start in visited:
                continue
            components += 1
            queue = deque([start])
            visited.add(start)
            while queue:
                node = queue.popleft()
                for edge in self.graph.adj(node):
                    nxt = edge.other(node)
                    if nxt not in visited:
                        visited.add(nxt)
                        queue.append(nxt)
        return components
