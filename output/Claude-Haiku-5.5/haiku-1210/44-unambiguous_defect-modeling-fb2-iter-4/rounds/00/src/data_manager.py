"""Subway network data management and integrity checking.

DataManager loads the network from subway_data.json, builds the Graph,
offers station-name standardization and lookup, and supports data updates
(adding lines, modifying stations, updating distances). DataIntegrityChecker
validates the loaded data (coverage, connections, distances, connectivity).
"""

import difflib
import json

from data_loader import DATA_FILE_PATH, load_subway_data
from models import Edge, Graph

# Representative main lines that must be present in the network.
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

# Plausible range of a single inter-station distance (meters).
PLAUSIBLE_MIN_DISTANCE_M = 50
PLAUSIBLE_MAX_DISTANCE_M = 10000


class StationNotFoundError(Exception):
    """Raised when a station name cannot be resolved to a known station."""

    def __init__(self, name, suggestions=None):
        super().__init__(f"Station '{name}' does not exist")
        self.name = name
        self.suggestions = list(suggestions or [])


def normalize_name(name):
    """Return a comparison key for a station name.

    Whitespace is removed, case is folded and a trailing "站" is dropped, so
    that "Line 1 Tiananmen West" and "tiananmen west站" map to the same key.
    """
    key = "".join(str(name).split()).casefold()
    if key.endswith("站") and len(key) > 1:
        key = key[:-1]
    return key


def _to_number(value):
    """Convert a JSON value to a number (int/float)."""
    if isinstance(value, bool):
        raise ValueError("boolean is not a valid number")
    if isinstance(value, (int, float)):
        return value
    return float(value)


def _json_number(value):
    """Return an int for integral floats, otherwise the value unchanged."""
    if isinstance(value, float) and value.is_integer():
        return int(value)
    return value


class DataManager:
    """Owns the subway Graph and the station/line data around it.

    Attributes:
        source_file: Path of the JSON file the data was loaded from.
        graph: The Graph built from the data.
        load_warnings: Problems found while building the graph from the file.
    """

    def __init__(self, source_file=DATA_FILE_PATH):
        self.source_file = source_file
        self.graph = Graph()
        self.load_warnings = []
        self._name_index = {}
        self._load()

    # ------------------------------------------------------------ loading
    def _load(self):
        data = load_subway_data(self.source_file)
        self.graph = Graph()
        self.load_warnings = []

        for entry in data.get("stations", []):
            if not isinstance(entry, dict):
                self.load_warnings.append("Skipped malformed station entry")
                continue
            name = str(entry.get("name", "")).strip()
            if not name:
                self.load_warnings.append("Skipped station entry without a name")
                continue
            if self.graph.has_station(name):
                self.load_warnings.append(f"Duplicate station entry '{name}' ignored")
                continue
            self.graph.add_station(name, self.graph.next_number())
            lines = [str(line) for line in entry.get("lines", []) or []]
            self.graph.set_station_lines(name, lines)

        for conn in data.get("connections", []):
            if not isinstance(conn, dict):
                self.load_warnings.append("Skipped malformed connection entry")
                continue
            src = str(conn.get("source", "")).strip()
            dst = str(conn.get("dest", "")).strip()
            line = str(conn.get("line", "")).strip()
            try:
                distance = _to_number(conn.get("distance"))
            except (TypeError, ValueError):
                self.load_warnings.append(f"Connection {src} - {dst} has an invalid distance")
                continue
            if not self.graph.has_station(src) or not self.graph.has_station(dst):
                self.load_warnings.append(
                    f"Connection {src} - {dst} ({line}) references an unknown station"
                )
                continue
            if distance < 0:
                self.load_warnings.append(f"Connection {src} - {dst} has a negative distance")
                continue
            self.graph.add_edge(
                Edge(self.graph.number_of(src), self.graph.number_of(dst), distance, line)
            )
        self._rebuild_index()

    def _rebuild_index(self):
        self._name_index = {normalize_name(n): n for n in self.graph.station_to_number}

    # ------------------------------------------------------------- lookup
    def resolve_station(self, name):
        """Return the canonical station name for ``name``, or None if unknown."""
        if name is None:
            return None
        text = str(name).strip()
        if not text:
            return None
        if self.graph.has_station(text):
            return text
        return self._name_index.get(normalize_name(text))

    def suggest_stations(self, name, limit=3):
        """Return up to ``limit`` station names similar to ``name``."""
        return difflib.get_close_matches(str(name).strip(), self.station_names(), n=limit, cutoff=0.4)

    def require_station(self, name):
        """Return the canonical name of a station or raise StationNotFoundError."""
        canonical = self.resolve_station(name)
        if canonical is None:
            raise StationNotFoundError(str(name).strip(), self.suggest_stations(name))
        return canonical

    def station_names(self):
        """Return all station names, sorted."""
        return sorted(self.graph.station_to_number)

    def line_names(self):
        """Return all line names known to the network, sorted."""
        lines = set()
        for station_lines in self.graph.station_lines.values():
            lines.update(station_lines)
        for edge in self.graph.edges():
            lines.add(edge.line)
        return sorted(lines)

    def stations_on_line(self, line):
        """Return the sorted station names that belong to ``line``."""
        names = set()
        for name, station_lines in self.graph.station_lines.items():
            if line in station_lines:
                names.add(name)
        for edge in self.graph.edges():
            if edge.line == line:
                names.add(self.graph.name_of(edge.source))
                names.add(self.graph.name_of(edge.dest))
        return sorted(names)

    # ------------------------------------------------------------ updates
    def add_line(self, line_name, station_names, distances):
        """Add a new line through an ordered list of stations.

        Unknown stations are created. ``distances`` gives the distance in
        meters between consecutive stations (len(station_names) - 1 values).

        Raises:
            ValueError: If the input is invalid or the line already exists.
        """
        line_name = str(line_name).strip()
        if not line_name:
            raise ValueError("Line name must not be empty")
        if line_name in self.line_names():
            raise ValueError(f"Line '{line_name}' already exists")
        if len(station_names) < 2:
            raise ValueError("A line needs at least two stations")
        if len(distances) != len(station_names) - 1:
            raise ValueError("Number of distances must be one less than number of stations")

        parsed_distances = []
        for value in distances:
            try:
                number = _to_number(value)
            except (TypeError, ValueError) as exc:
                raise ValueError(f"Invalid distance '{value}'") from exc
            if number <= 0:
                raise ValueError("Distances must be positive")
            parsed_distances.append(number)

        names = [str(n).strip() for n in station_names]
        canonical = []
        for raw in names:
            resolved = self.resolve_station(raw)
            canonical.append(resolved if resolved is not None else raw)
        if len(set(canonical)) != len(canonical):
            raise ValueError("A line cannot contain the same station twice")

        for raw, name in zip(names, canonical):
            if not self.graph.has_station(name):
                self.graph.add_station(name, self.graph.next_number())

        for i, dist in enumerate(parsed_distances):
            a = self.graph.number_of(canonical[i])
            b = self.graph.number_of(canonical[i + 1])
            self.graph.add_edge(Edge(a, b, dist, line_name))

        for name in canonical:
            lines = list(self.graph.station_lines.get(name, []))
            if line_name not in lines:
                lines.append(line_name)
            self.graph.set_station_lines(name, lines)
        self._rebuild_index()

    def update_station(self, name, new_name=None, lines=None):
        """Rename a station and/or replace its list of lines.

        Raises:
            StationNotFoundError: If the station does not exist.
            ValueError: If the new name is already used.
        """
        canonical = self.require_station(name)
        if new_name is not None:
            new_text = str(new_name).strip()
            if not new_text:
                raise ValueError("New station name must not be empty")
            existing = self.resolve_station(new_text)
            if existing is not None and existing != canonical:
                raise ValueError(f"Station '{existing}' already exists")
            if new_text != canonical:
                self.graph.rename_station(canonical, new_text)
                canonical = new_text
        if lines is not None:
            self.graph.set_station_lines(canonical, [str(l).strip() for l in lines if str(l).strip()])
        self._rebuild_index()
        return canonical

    def update_distance(self, name_a, name_b, distance):
        """Update the distance (meters) of the connection between two stations.

        Returns:
            int: Number of connections updated.

        Raises:
            StationNotFoundError: If a station does not exist.
            ValueError: If the distance is invalid or no connection exists.
        """
        a = self.graph.number_of(self.require_station(name_a))
        b = self.graph.number_of(self.require_station(name_b))
        try:
            value = _to_number(distance)
        except (TypeError, ValueError) as exc:
            raise ValueError(f"Invalid distance '{distance}'") from exc
        if value <= 0:
            raise ValueError("Distance must be positive")
        edges = self.graph.find_edges(a, b)
        if not edges:
            raise ValueError("No direct connection exists between these stations")
        for edge in edges:
            edge.distance = value
        return len(edges)

    # ------------------------------------------------------- persistence
    def to_dict(self):
        """Return the current network in the same structure as the data file."""
        g = self.graph
        stations = []
        for number in g.nodes():
            name = g.name_of(number)
            stations.append({"name": name, "lines": list(g.station_lines.get(name, []))})
        connections = []
        for edge in g.edges():
            connections.append({
                "source": g.name_of(edge.source),
                "dest": g.name_of(edge.dest),
                "distance": _json_number(edge.distance),
                "line": edge.line,
            })
        return {"stations": stations, "connections": connections}

    def save(self, path):
        """Write the current network to a JSON file and return the path."""
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(self.to_dict(), handle, ensure_ascii=False, indent=2)
        return path


class DataIntegrityChecker:
    """Validates the data held by a DataManager.

    Attributes:
        manager: The DataManager under test.
        last_check_passed: Result of the last run() call.
        error_messages: Errors found by the last run() call.
        warnings: Non-fatal findings of the last run() call.
    """

    def __init__(self, manager):
        self.manager = manager
        self.last_check_passed = False
        self.error_messages = []
        self.warnings = []

    def run(self):
        """Run all checks. Returns True if no errors were found."""
        self.error_messages = []
        self.warnings = []
        self._check_coverage()
        self._check_connections()
        self._check_distances()
        self._check_connectivity()
        self.last_check_passed = not self.error_messages
        return self.last_check_passed

    def _check_coverage(self):
        if not self.manager.station_names():
            self.error_messages.append("No stations found in the network data")
            return
        for line in REQUIRED_MAIN_LINES:
            stops = self.manager.stations_on_line(line)
            if not stops:
                self.error_messages.append(f"Main line '{line}' is not represented in the data")
            elif len(stops) < 2:
                self.error_messages.append(f"Main line '{line}' has fewer than two stations")

    def _check_connections(self):
        for message in self.manager.load_warnings:
            self.error_messages.append(message)
        g = self.manager.graph
        seen = set()
        for edge in g.edges():
            src_name = g.name_of(edge.source)
            dst_name = g.name_of(edge.dest)
            if edge.source == edge.dest:
                self.error_messages.append(f"Self-loop connection at '{src_name}'")
                continue
            key = (min(edge.source, edge.dest), max(edge.source, edge.dest), edge.line)
            if key in seen:
                self.warnings.append(f"Duplicate connection {src_name} - {dst_name} ({edge.line})")
            seen.add(key)
            for name in (src_name, dst_name):
                if edge.line not in g.station_lines.get(name, []):
                    self.warnings.append(
                        f"Station '{name}' is connected on '{edge.line}' but does not list that line"
                    )
        for name in g.station_to_number:
            if not g.adjacent(g.number_of(name)):
                self.error_messages.append(f"Station '{name}' has no connections")

    def _check_distances(self):
        for edge in self.manager.graph.edges():
            label = f"{self.manager.graph.name_of(edge.source)} - {self.manager.graph.name_of(edge.dest)}"
            if edge.distance <= 0:
                self.error_messages.append(f"Non-positive distance {edge.distance} m on {label}")
            elif edge.distance < PLAUSIBLE_MIN_DISTANCE_M or edge.distance > PLAUSIBLE_MAX_DISTANCE_M:
                self.warnings.append(f"Suspicious distance {edge.distance} m on {label}")

    def _check_connectivity(self):
        components = self.manager.graph.connected_components()
        if len(components) > 1:
            self.error_messages.append(f"Network is split into {len(components)} disconnected components")

    def report(self):
        """Return a human-readable report of the last run."""
        lines = ["Data integrity check: " + ("PASSED" if self.last_check_passed else "FAILED")]
        lines.append(f"Stations: {self.manager.graph.node_count}, connections: {self.manager.graph.edge_count}")
        for message in self.error_messages:
            lines.append(f"  [ERROR] {message}")
        for message in self.warnings:
            lines.append(f"  [WARN]  {message}")
        if not self.error_messages and not self.warnings:
            lines.append("  No problems found.")
        return "\n".join(lines)
