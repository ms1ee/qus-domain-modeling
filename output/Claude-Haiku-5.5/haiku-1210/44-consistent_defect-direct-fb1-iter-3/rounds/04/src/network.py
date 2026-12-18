"""Subway network model: station registry, graph construction and data management.

``SubwayNetwork`` keeps the raw dataset in memory, builds the weighted directed
``Graph`` from it, resolves user-supplied station names, performs integrity
checks and supports data updates (new lines, station edits, distance edits).
Every update rebuilds the graph so that queries always see consistent data.
"""

import copy
import difflib
import json
from collections import deque

from data_loader import DATA_FILE_PATH, load_subway_data
from models import Edge, Graph


# Minimum similarity ratio for an unknown name to be matched to a station.
MIN_MATCH_RATIO = 0.5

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

# Representative stations used for coverage checks.
REPRESENTATIVE_STATIONS = (
    "Xizhimen",
    "Dongzhimen",
    "Sihui",
    "Fuxingmen",
)

# Plausible distance range between adjacent stations (meters).
MIN_REASONABLE_DISTANCE = 100
MAX_REASONABLE_DISTANCE = 10000


class NetworkError(Exception):
    """Base error for network model problems."""


class StationNotFoundError(NetworkError):
    """Raised when a station name cannot be matched to any known station."""


def _normalize(text):
    """Normalize a name for comparison: lower case, letters and digits only."""
    return "".join(ch for ch in str(text).casefold() if ch.isalnum())


def _validate_distance(distance):
    """Return the distance as a positive integer number of meters."""
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise NetworkError("Distance must be a number of meters")
    if distance <= 0:
        raise NetworkError("Distance must be positive")
    return int(round(distance))


class SubwayNetwork:
    """In-memory model of the Beijing Subway network.

    Attributes:
        graph: The weighted directed ``Graph`` (station numbers as vertices).
        station_to_number: Mapping from official station name to station number.
        number_to_name: Mapping from station number to official station name.
    """

    def __init__(self, data):
        self._validate_data(data)
        self._data = copy.deepcopy(data)
        self._build()

    @classmethod
    def from_file(cls, path=DATA_FILE_PATH):
        """Create a network from the subway dataset file."""
        return cls(load_subway_data(path))

    # ------------------------------------------------------------------
    # Construction
    # ------------------------------------------------------------------
    @staticmethod
    def _validate_data(data):
        """Check the structure of the raw dataset."""
        if not isinstance(data, dict):
            raise NetworkError("Subway data must be a JSON object")
        stations = data.get("stations")
        connections = data.get("connections")
        if not isinstance(stations, list) or not isinstance(connections, list):
            raise NetworkError("Subway data must contain 'stations' and 'connections' lists")

        for station in stations:
            if not isinstance(station, dict):
                raise NetworkError("Each station entry must be an object")
            name = station.get("name")
            if not isinstance(name, str) or not name.strip():
                raise NetworkError("Each station needs a non-empty 'name'")
            lines = station.get("lines", [])
            if not isinstance(lines, list) or not all(isinstance(item, str) for item in lines):
                raise NetworkError(f"Station '{name}' has an invalid 'lines' list")

        for conn in connections:
            if not isinstance(conn, dict):
                raise NetworkError("Each connection entry must be an object")
            for key in ("source", "dest", "line"):
                value = conn.get(key)
                if not isinstance(value, str) or not value:
                    raise NetworkError(f"Connection field '{key}' must be a non-empty string")
            _validate_distance(conn.get("distance"))

    def _build(self):
        """(Re)build the station registry and the graph from the raw data."""
        lines_by_name = {}
        for station in self._data["stations"]:
            name = station["name"]
            lines = lines_by_name.setdefault(name, [])
            for line in station.get("lines", []):
                if line not in lines:
                    lines.append(line)

        for conn in self._data["connections"]:
            for name in (conn["source"], conn["dest"]):
                lines_by_name.setdefault(name, [])
        for conn in self._data["connections"]:
            for name in (conn["source"], conn["dest"]):
                if not lines_by_name[name]:
                    lines_by_name[name].append(conn["line"])

        self.station_to_number = {}
        self.number_to_name = {}
        self._norm_index = {}
        self._lines_by_name = lines_by_name
        graph = Graph()

        for number, name in enumerate(lines_by_name.keys()):
            self.station_to_number[name] = number
            self.number_to_name[number] = name
            self._norm_index.setdefault(_normalize(name), name)
            graph.set_station_lines(name, lines_by_name[name])
            graph.add_vertex(number)

        listed = {(conn["source"], conn["dest"], conn["line"]) for conn in self._data["connections"]}
        for conn in self._data["connections"]:
            source = self.station_to_number[conn["source"]]
            dest = self.station_to_number[conn["dest"]]
            distance = int(round(conn["distance"]))
            graph.add_edge(Edge(source, dest, distance, conn["line"]))
            # Subway segments run in both directions. If the dataset lists only
            # one direction, the reverse direction is added with the same data.
            if (conn["dest"], conn["source"], conn["line"]) not in listed:
                graph.add_edge(Edge(dest, source, distance, conn["line"]))
                listed.add((conn["dest"], conn["source"], conn["line"]))

        self.graph = graph

    # ------------------------------------------------------------------
    # Queries
    # ------------------------------------------------------------------
    def station_names(self):
        """Return all official station names in registry order."""
        return list(self.station_to_number.keys())

    def lines(self):
        """Return a sorted list of all line names in the network."""
        names = set()
        for lines in self._lines_by_name.values():
            names.update(lines)
        return sorted(names)

    def lines_of(self, station_name):
        """Return the lines serving an official station name."""
        return list(self._lines_by_name.get(station_name, []))

    def stations_on_line(self, line):
        """Return the official station names served by ``line``."""
        return [name for name, lines in self._lines_by_name.items() if line in lines]

    def transfer_stations(self):
        """Return names of stations served by more than one line."""
        return [name for name, lines in self._lines_by_name.items() if len(lines) > 1]

    def canonical_line(self, name):
        """Return the official line name matching ``name`` (case/space-insensitive), or None."""
        normalized = _normalize(name)
        for line in self.lines():
            if _normalize(line) == normalized:
                return line
        return None

    def resolve_station(self, name):
        """Standardize a user-supplied station name.

        Exact and normalized (case/punctuation-insensitive) matches are
        accepted directly. Other names are matched to the most similar station
        if the similarity is high enough.

        Returns:
            tuple: ``(official_name, exact_match)``.

        Raises:
            StationNotFoundError: If no station is similar enough.
        """
        if not isinstance(name, str) or not name.strip():
            raise StationNotFoundError("Station name must not be empty")
        raw = name.strip()
        if raw in self.station_to_number:
            return raw, True

        normalized = _normalize(raw)
        if not normalized:
            raise StationNotFoundError(f"Station '{raw}' does not exist, please check the station name")
        if normalized in self._norm_index:
            return self._norm_index[normalized], True

        candidates = list(self._norm_index.keys())
        best = difflib.get_close_matches(normalized, candidates, n=1, cutoff=0.0)
        if not best:
            raise StationNotFoundError(f"Station '{raw}' does not exist, please check the station name")
        ratio = difflib.SequenceMatcher(None, normalized, best[0]).ratio()
        if ratio < MIN_MATCH_RATIO:
            raise StationNotFoundError(f"Station '{raw}' does not exist, please check the station name")
        return self._norm_index[best[0]], False

    # ------------------------------------------------------------------
    # Data management
    # ------------------------------------------------------------------
    def _find_station_entry(self, name, create=True):
        """Return the raw station entry for ``name``, optionally creating it."""
        for entry in self._data["stations"]:
            if entry["name"] == name:
                return entry
        if not create:
            return None
        entry = {"name": name, "lines": []}
        self._data["stations"].append(entry)
        return entry

    def add_line(self, line_name, station_names, distances):
        """Add a new line with an ordered list of stations.

        Stations that already exist are reused (the new line is added to their
        line list); unknown stations are created. Each segment is added in both
        directions, since subway trains run in both directions.

        Args:
            line_name: Name of the new line.
            station_names: Ordered list of station names (at least two).
            distances: Distances in meters between consecutive stations.

        Raises:
            NetworkError: If the input is invalid.
        """
        line_name = (line_name or "").strip()
        if not line_name:
            raise NetworkError("Line name must not be empty")
        if line_name in self.lines():
            raise NetworkError(f"Line '{line_name}' already exists")
        station_names = [str(name).strip() for name in station_names]
        if len(station_names) < 2:
            raise NetworkError("A new line needs at least two stations")
        if len({_normalize(name) for name in station_names}) != len(station_names):
            raise NetworkError("A line cannot contain duplicate stations")
        if len(distances) != len(station_names) - 1:
            raise NetworkError("Number of distances must be one less than the number of stations")
        clean_distances = [_validate_distance(d) for d in distances]

        for name in station_names:
            entry = self._find_station_entry(name)
            if line_name not in entry["lines"]:
                entry["lines"].append(line_name)

        for index, distance in enumerate(clean_distances):
            first = station_names[index]
            second = station_names[index + 1]
            self._data["connections"].append(
                {"source": first, "dest": second, "distance": distance, "line": line_name}
            )
            self._data["connections"].append(
                {"source": second, "dest": first, "distance": distance, "line": line_name}
            )
        self._build()

    def modify_station(self, old_name, new_name=None, add_lines=(), remove_lines=()):
        """Rename a station and/or change its line membership.

        Raises:
            NetworkError: If the station is unknown or the new name is taken.
        """
        if old_name not in self.station_to_number:
            raise NetworkError(f"Station '{old_name}' does not exist")
        target_name = old_name
        if new_name and new_name.strip() and new_name.strip() != old_name:
            target_name = new_name.strip()
            if target_name in self.station_to_number:
                raise NetworkError(f"Station '{target_name}' already exists")
            for conn in self._data["connections"]:
                if conn["source"] == old_name:
                    conn["source"] = target_name
                if conn["dest"] == old_name:
                    conn["dest"] = target_name
            for entry in self._data["stations"]:
                if entry["name"] == old_name:
                    entry["name"] = target_name

        entry = self._find_station_entry(target_name)
        for line in add_lines:
            if line not in entry["lines"]:
                entry["lines"].append(line)
        for line in remove_lines:
            if line in entry["lines"]:
                entry["lines"].remove(line)
        self._build()

    def update_distance(self, source, dest, distance, line=None):
        """Update the distance between two adjacent stations.

        Both stored directions of the segment are updated when present.

        Returns:
            int: Number of connection records changed.

        Raises:
            NetworkError: If no matching connection exists.
        """
        clean = _validate_distance(distance)
        matches = [
            conn
            for conn in self._data["connections"]
            if ((conn["source"] == source and conn["dest"] == dest)
                or (conn["source"] == dest and conn["dest"] == source))
            and (line is None or conn["line"] == line)
        ]
        if not matches:
            raise NetworkError(f"No connection found between '{source}' and '{dest}'")
        for conn in matches:
            conn["distance"] = clean
        self._build()
        return len(matches)

    def to_dict(self):
        """Return a copy of the current dataset as a dictionary."""
        return copy.deepcopy(self._data)

    def save(self, path):
        """Write the current dataset to a JSON file."""
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(self._data, handle, ensure_ascii=False, indent=2)

    # ------------------------------------------------------------------
    # Integrity checks
    # ------------------------------------------------------------------
    def check_integrity(self):
        """Run data integrity checks.

        Checks performed:
            * station data coverage (main lines and representative stations),
            * duplicate station entries and empty datasets,
            * connection integrity (self loops, line membership, reverse
              directions, duplicate records, isolated stations, connectivity),
            * distance accuracy (positive and within a plausible range).

        Returns:
            dict: ``{"errors": [...], "warnings": [...], "passed": bool}``.
        """
        errors = []
        warnings = []
        stations = self._data["stations"]
        connections = self._data["connections"]

        if not stations:
            errors.append("No stations defined")
        if not connections:
            errors.append("No connections defined")

        seen_names = set()
        for entry in stations:
            if entry["name"] in seen_names:
                errors.append(f"Duplicate station entry: '{entry['name']}'")
            seen_names.add(entry["name"])

        # Coverage checks.
        available_lines = set(self.lines())
        for line in REQUIRED_MAIN_LINES:
            if line not in available_lines:
                warnings.append(f"Main line '{line}' is missing from the station data")
            elif len(self.stations_on_line(line)) < 2:
                warnings.append(f"Main line '{line}' has fewer than two stations")
        for name in REPRESENTATIVE_STATIONS:
            if _normalize(name) not in self._norm_index:
                warnings.append(f"Representative station '{name}' is not in the station data")

        # Connection checks.
        directed = {(conn["source"], conn["dest"], conn["line"]) for conn in connections}
        seen_records = set()
        for conn in connections:
            source, dest, line = conn["source"], conn["dest"], conn["line"]
            distance = conn["distance"]
            label = f"{source} -> {dest} ({line})"
            if source == dest:
                errors.append(f"Self-loop connection at '{source}'")
            if (source, dest, line) in seen_records:
                warnings.append(f"Duplicate connection record: {label}")
            seen_records.add((source, dest, line))
            if (dest, source, line) not in directed:
                warnings.append(f"One-way connection without reverse direction: {label}")
            for end in (source, dest):
                if line not in self.lines_of(end):
                    warnings.append(f"Station '{end}' is not listed on line '{line}'")
            if not MIN_REASONABLE_DISTANCE <= distance <= MAX_REASONABLE_DISTANCE:
                warnings.append(f"Distance {distance} m outside plausible range: {label}")

        # Isolated stations and connectivity.
        undirected = {number: set() for number in self.number_to_name}
        for edge in self.graph.edges():
            undirected[edge.source].add(edge.dest)
            undirected[edge.dest].add(edge.source)
        for number, neighbours in undirected.items():
            if not neighbours:
                warnings.append(f"Station '{self.number_to_name[number]}' has no connections")

        if undirected:
            remaining = set(undirected.keys())
            components = 0
            while remaining:
                components += 1
                start = remaining.pop()
                queue = deque([start])
                while queue:
                    current = queue.popleft()
                    for neighbour in undirected[current]:
                        if neighbour in remaining:
                            remaining.remove(neighbour)
                            queue.append(neighbour)
            if components > 1:
                warnings.append(f"Network is split into {components} disconnected parts")

        return {"errors": errors, "warnings": warnings, "passed": not errors}
