"""Subway network model: station registry, graph construction, data
management (updates), and data integrity checks."""

from collections import deque

from data_loader import DATA_FILE_PATH, DataLoadError, load_subway_data, save_subway_data
from models import Edge, Graph

# Representative stations of main lines used for coverage checks.
REPRESENTATIVE_STATIONS = {
    "Line 1": ["苹果园", "天安门东", "国贸"],
    "Line 2": ["西直门", "东直门", "建国门"],
    "Line 4": ["圆明园", "北京南站"],
    "Line 5": ["天通苑北", "宋家庄"],
}

# Plausible range for a single inter-station distance (meters).
MIN_PLAUSIBLE_DISTANCE_M = 50
MAX_PLAUSIBLE_DISTANCE_M = 20000


class StationNotFoundError(Exception):
    """Raised when a station name is not part of the network."""


class SubwayNetwork:
    """In-memory model of the subway network.

    Attributes:
        station_to_number: dict station name -> station number.
        number_to_name: dict station number -> station name.
        graph: Graph instance holding the weighted adjacency structure.
        line_stations: dict line name -> ordered list of station names.
        load_warnings: list of messages produced while building the network.
    """

    def __init__(self, name="Beijing Subway"):
        self.name = name
        self.station_to_number = {}
        self.number_to_name = {}
        self.graph = Graph()
        self.line_stations = {}
        self.load_warnings = []
        self._next_number = 0

    # ----- basic queries -------------------------------------------------
    @property
    def node_count(self):
        return self.graph.vertex_count

    @property
    def edge_count(self):
        return self.graph.edge_count

    def station_names(self):
        return sorted(self.station_to_number)

    def line_names(self):
        return sorted(self.line_stations)

    def find_station_name(self, name):
        """Return the standard station name matching ``name`` or None."""
        if name is None:
            return None
        cleaned = name.strip()
        return cleaned if cleaned in self.station_to_number else None

    def get_station_number(self, name):
        """Return the station number for ``name``.

        Raises:
            StationNotFoundError: If the station does not exist.
        """
        standard = self.find_station_name(name)
        if standard is None:
            raise StationNotFoundError(f"Station '{name}' does not exist")
        return self.station_to_number[standard]

    def station_name(self, number):
        return self.number_to_name[number]

    def lines_of(self, name):
        return list(self.graph.station_lines.get(name, []))

    def is_transfer_station(self, name):
        return len(self.lines_of(name)) > 1

    # ----- construction / updates ----------------------------------------
    def _register_line_station(self, line, name):
        names = self.line_stations.setdefault(line, [])
        if name not in names:
            names.append(name)

    def add_station(self, name, lines=()):
        """Add a station (or merge lines into an existing one); return its number."""
        name = name.strip()
        if name in self.station_to_number:
            number = self.station_to_number[name]
            current = self.graph.station_lines.get(name, [])
            merged = list(current)
            for line in lines:
                if line not in merged:
                    merged.append(line)
            self.graph.set_station_lines(name, merged)
        else:
            number = self._next_number
            self._next_number += 1
            self.station_to_number[name] = number
            self.number_to_name[number] = name
            self.graph.add_vertex(number)
            self.graph.set_station_lines(name, list(lines))
        for line in self.graph.station_lines.get(name, []):
            self._register_line_station(line, name)
        return number

    def add_connection(self, src_name, dst_name, distance, line):
        """Add a connection between two stations on ``line``.

        Unknown stations are created automatically.

        Raises:
            ValueError: On invalid distance, self loops, or duplicate connections.
        """
        if isinstance(distance, bool) or not isinstance(distance, (int, float)) or distance <= 0:
            raise ValueError(f"Invalid distance {distance!r} between '{src_name}' and '{dst_name}'")
        src_name = src_name.strip()
        dst_name = dst_name.strip()
        if src_name == dst_name:
            raise ValueError(f"Connection from '{src_name}' to itself is not allowed")
        src = self.add_station(src_name, [line])
        dst = self.add_station(dst_name, [line])
        for existing in self.graph.adjacent(src):
            if existing.other(src) == dst and existing.line == line:
                raise ValueError(f"Duplicate connection {src_name} - {dst_name} on {line}")
        edge = Edge(src, dst, distance, line)
        self.graph.add_edge(edge)
        self._register_line_station(line, src_name)
        self._register_line_station(line, dst_name)
        return edge

    def add_line(self, line_name, station_names, distances):
        """Add a new line from an ordered station list and consecutive distances.

        Args:
            line_name: Name of the new line.
            station_names: Ordered list of station names (at least two).
            distances: List of len(station_names)-1 distances in meters.
        """
        if line_name in self.line_stations:
            raise ValueError(f"Line '{line_name}' already exists")
        if len(station_names) < 2:
            raise ValueError("A line needs at least two stations")
        if len(distances) != len(station_names) - 1:
            raise ValueError("Number of distances must be one less than the number of stations")
        for i in range(len(station_names) - 1):
            self.add_connection(station_names[i], station_names[i + 1], distances[i], line_name)

    def modify_station(self, old_name, new_name=None, add_lines=(), remove_lines=()):
        """Rename a station and/or change its line affiliations.

        Returns:
            The (possibly new) station name.
        """
        number = self.get_station_number(old_name)
        current = old_name
        if new_name and new_name.strip() and new_name.strip() != old_name:
            new_name = new_name.strip()
            if new_name in self.station_to_number:
                raise ValueError(f"Station '{new_name}' already exists")
            del self.station_to_number[old_name]
            self.station_to_number[new_name] = number
            self.number_to_name[number] = new_name
            self.graph.station_lines[new_name] = self.graph.station_lines.pop(old_name, [])
            for names in self.line_stations.values():
                for i, existing in enumerate(names):
                    if existing == old_name:
                        names[i] = new_name
            current = new_name
        for line in remove_lines:
            lines = self.graph.station_lines.get(current, [])
            if line in lines:
                lines.remove(line)
            names = self.line_stations.get(line)
            if names and current in names:
                names.remove(current)
        for line in add_lines:
            lines = self.graph.station_lines.setdefault(current, [])
            if line not in lines:
                lines.append(line)
            self._register_line_station(line, current)
        return current

    def update_distance(self, src_name, dst_name, distance, line=None):
        """Update the distance of the connection(s) between two stations.

        Returns:
            Number of connections updated.

        Raises:
            KeyError: If no matching connection exists.
            ValueError: If the distance is invalid.
        """
        if isinstance(distance, bool) or not isinstance(distance, (int, float)) or distance <= 0:
            raise ValueError("Distance must be a positive number of meters")
        src = self.get_station_number(src_name)
        dst = self.get_station_number(dst_name)
        count = 0
        for edge in self.graph.adjacent(src):
            if edge.other(src) == dst and (line is None or edge.line == line):
                edge.distance = distance
                edge.weight = distance
                count += 1
        if count == 0:
            raise KeyError(f"No connection between '{src_name}' and '{dst_name}'")
        return count

    # ----- serialisation -------------------------------------------------
    def to_data(self):
        """Return the network as a dict in the subway_data.json layout."""
        stations = []
        for number in sorted(self.number_to_name):
            name = self.number_to_name[number]
            stations.append({"name": name, "lines": self.lines_of(name)})
        connections = []
        for edge in self.graph.edges():
            connections.append({
                "source": self.number_to_name[edge.source],
                "dest": self.number_to_name[edge.dest],
                "distance": edge.distance,
                "line": edge.line,
            })
        return {"stations": stations, "connections": connections}

    # ----- integrity -----------------------------------------------------
    def _count_components(self):
        seen = set()
        components = 0
        for vertex in self.graph.vertices():
            if vertex in seen:
                continue
            components += 1
            queue = deque([vertex])
            seen.add(vertex)
            while queue:
                current = queue.popleft()
                for edge in self.graph.adjacent(current):
                    nxt = edge.other(current)
                    if nxt not in seen:
                        seen.add(nxt)
                        queue.append(nxt)
        return components

    def check_integrity(self):
        """Run data integrity checks.

        Returns:
            List of human-readable issue strings (empty if no issue was found).
        """
        issues = list(self.load_warnings)

        # Coverage of representative stations of main lines.
        for line, representatives in REPRESENTATIVE_STATIONS.items():
            if line not in self.line_stations:
                issues.append(f"Coverage: main line '{line}' has no data")
                continue
            for station in representatives:
                if station not in self.station_to_number:
                    issues.append(f"Coverage: representative station '{station}' of {line} is missing")

        # Station-level consistency and isolated stations.
        for name in self.station_names():
            if not self.graph.adjacent(self.station_to_number[name]):
                issues.append(f"Connectivity: station '{name}' has no connections")
            for line in self.lines_of(name):
                if name not in self.line_stations.get(line, []):
                    issues.append(f"Consistency: station '{name}' missing from line index of {line}")

        # Connection-level checks.
        seen = set()
        for edge in self.graph.edges():
            src_name = self.number_to_name[edge.source]
            dst_name = self.number_to_name[edge.dest]
            key = (min(src_name, dst_name), max(src_name, dst_name), edge.line)
            if key in seen:
                issues.append(f"Connectivity: duplicate connection {src_name} - {dst_name} on {edge.line}")
            seen.add(key)
            for endpoint in (src_name, dst_name):
                if edge.line not in self.lines_of(endpoint):
                    issues.append(f"Consistency: station '{endpoint}' is not registered on {edge.line}")
            if not (MIN_PLAUSIBLE_DISTANCE_M <= edge.distance <= MAX_PLAUSIBLE_DISTANCE_M):
                issues.append(
                    f"Accuracy: distance {edge.distance} m between '{src_name}' and "
                    f"'{dst_name}' ({edge.line}) is outside the plausible range"
                )

        components = self._count_components() if self.graph.vertex_count else 0
        if components > 1:
            issues.append(f"Connectivity: network has {components} disconnected components")
        return issues


def build_network(data):
    """Build a SubwayNetwork from a dataset dict."""
    network = SubwayNetwork()
    for station in data.get("stations", []):
        network.add_station(station["name"], station.get("lines", []))
    for conn in data.get("connections", []):
        try:
            network.add_connection(conn["source"], conn["dest"], conn["distance"], conn["line"])
        except ValueError as exc:
            network.load_warnings.append(f"Data: skipped connection ({exc})")
    return network


class DataManager:
    """Loads and stores the subway dataset.

    Attributes:
        data_source_path: Path of the JSON dataset file.
    """

    def __init__(self, data_source_path=DATA_FILE_PATH):
        self.data_source_path = data_source_path

    def load(self):
        """Load the dataset file and return a SubwayNetwork.

        Raises:
            DataLoadError: If the dataset cannot be loaded.
        """
        data = load_subway_data(self.data_source_path)
        return build_network(data)

    def save(self, network, path=None):
        """Persist the network to a JSON file (defaults to the source path)."""
        try:
            save_subway_data(path or self.data_source_path, network.to_data())
        except OSError as exc:
            raise DataLoadError(f"Cannot save subway data: {exc}") from exc
