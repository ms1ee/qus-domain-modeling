"""Subway network data management.

Responsibilities:
- Build the station-number mapping and the weighted graph from the dataset.
- Resolve user-supplied station names to official names.
- Provide data update operations (add line, modify station, update distance).
- Run data integrity checks (coverage, connections, distances, connectivity).
"""

import copy
import difflib
import re
from collections import deque

from data_loader import (DATA_FILE_PATH, load_subway_data,
                         save_subway_data, validate_subway_data)
from models import Edge, Graph

# Representative stations of the main lines, used for the coverage check.
REPRESENTATIVE_STATIONS = {
    "Line 1": ["苹果园", "天安门东", "国贸"],
    "Line 2": ["西直门", "东直门", "建国门"],
    "Line 4": ["海淀黄庄", "动物园", "北京南站"],
    "Line 5": ["北新桥", "东单", "宋家庄"],
    "Line 6": ["海淀五路居", "北海北", "草房"],
    "Line 8": ["鼓楼大街", "什刹海"],
    "Line 10": ["国贸", "北京南站"],
    "Line 13": ["西直门", "回龙观"],
    "Line 14": ["方庄", "北京南站"],
    "Line 15": ["望京东"],
    "Changping Line": ["西二旗"],
    "Yizhuang Line": ["亦庄火车站"],
    "Fangshan Line": ["郭公庄"],
    "Airport Line": ["T3航站楼"],
}

# Distance sanity range (meters) between adjacent stations, used for warnings.
MIN_REASONABLE_DISTANCE = 100
MAX_REASONABLE_DISTANCE = 5000


class DataError(Exception):
    """Raised when a data operation is invalid."""


class StationNotFoundError(DataError):
    """Raised when a station name cannot be resolved.

    Attributes:
        name: The name that was looked up.
        suggestions: Up to three close official station names.
    """

    def __init__(self, name, suggestions=None):
        super().__init__(f"Station '{name}' does not exist")
        self.name = name
        self.suggestions = list(suggestions or [])


class IntegrityResult:
    """Outcome of a data integrity check.

    Attributes:
        errors: List of error messages (make the check fail).
        warnings: List of warning messages (informational).
    """

    def __init__(self):
        self.errors = []
        self.warnings = []

    @property
    def passed(self):
        """True when there are no errors."""
        return not self.errors


def _station_key(name):
    """Normalise a station name for lenient lookup (ignore spaces, case, trailing '站')."""
    text = "".join(str(name).split()).lower()
    if text.endswith("站") and len(text) > 1:
        text = text[:-1]
    return text


def _line_sort_key(line):
    """Sort lines naturally, e.g. 'Line 2' before 'Line 10'."""
    match = re.search(r"\d+", line)
    if match:
        return (0, int(match.group()), line)
    return (1, 0, line)


def _validate_distance(distance):
    """Return a positive integer distance in meters or raise DataError."""
    if isinstance(distance, bool):
        raise DataError(f"Invalid distance {distance!r}")
    try:
        value = int(distance)
    except (TypeError, ValueError) as exc:
        raise DataError(f"Invalid distance {distance!r}") from exc
    if value <= 0 or value != float(distance):
        raise DataError(f"Distance must be a positive whole number of meters, got {distance!r}")
    return value


class SubwayNetwork:
    """In-memory Beijing Subway network.

    Attributes:
        data: Deep copy of the dataset dictionary (the source of truth).
        station_to_number: ``{station name: station number}``.
        number_to_name: ``number_to_name[n]`` is the name of station ``n``.
        graph: The :class:`models.Graph` built from ``data``.
    """

    def __init__(self, data=None):
        if data is None:
            data = load_subway_data()
        self.data = copy.deepcopy(validate_subway_data(data))
        self.station_to_number = {}
        self.number_to_name = []
        self.graph = Graph()
        self._key_index = {}
        self.rebuild()

    # ------------------------------------------------------------------
    # Construction
    # ------------------------------------------------------------------
    def rebuild(self):
        """(Re)build the station mapping and graph from ``self.data``."""
        names = {}  # ordered: station name -> list of lines
        for station in self.data["stations"]:
            lines = names.setdefault(station["name"], [])
            for line in station.get("lines", []):
                if line not in lines:
                    lines.append(line)
        for conn in self.data["connections"]:
            for key in ("source", "dest"):
                if conn[key] not in names:
                    names[conn[key]] = [conn["line"]]

        self.station_to_number = {}
        self.number_to_name = []
        self._key_index = {}
        graph = Graph()
        for number, name in enumerate(names):
            self.station_to_number[name] = number
            self.number_to_name.append(name)
            self._key_index.setdefault(_station_key(name), name)
            graph.add_vertex(number)
            graph.set_station_lines(name, names[name])

        for conn in self.data["connections"]:
            graph.add_edge(Edge(self.station_to_number[conn["source"]],
                                self.station_to_number[conn["dest"]],
                                conn["distance"],
                                conn["line"]))
        self.graph = graph

    # ------------------------------------------------------------------
    # Queries
    # ------------------------------------------------------------------
    def station_names(self):
        """Return all official station names in number order."""
        return list(self.number_to_name)

    def has_station(self, name):
        """Return True if the exact official station name exists."""
        return name in self.station_to_number

    def number_of(self, name):
        """Return the station number for an official name."""
        if name not in self.station_to_number:
            raise StationNotFoundError(name)
        return self.station_to_number[name]

    def name_of(self, number):
        """Return the official name for a station number."""
        return self.number_to_name[number]

    def lines_of(self, name):
        """Return the list of line names serving a station."""
        return self.graph.lines_of(name)

    def all_lines(self):
        """Return all line names, sorted naturally."""
        lines = set()
        for station in self.data["stations"]:
            lines.update(station.get("lines", []))
        for conn in self.data["connections"]:
            lines.add(conn["line"])
        return sorted(lines, key=_line_sort_key)

    def stations_on_line(self, line):
        """Return the names of stations served by ``line``."""
        return [name for name in self.number_to_name if line in self.lines_of(name)]

    def resolve_station(self, raw_name):
        """Map user input to an official station name.

        Matching ignores surrounding/internal whitespace, letter case and a
        trailing '站'. If nothing matches, close suggestions are attached to
        the raised error.

        Raises:
            StationNotFoundError: If the station cannot be identified.
        """
        if raw_name is None:
            raise StationNotFoundError("")
        text = " ".join(str(raw_name).split())
        if not text:
            raise StationNotFoundError("")
        if text in self.station_to_number:
            return text
        found = self._key_index.get(_station_key(text))
        if found is not None:
            return found
        suggestions = difflib.get_close_matches(text, self.number_to_name, n=3, cutoff=0.6)
        raise StationNotFoundError(text, suggestions)

    # ------------------------------------------------------------------
    # Data updates
    # ------------------------------------------------------------------
    def _station_entry(self, name, create=False):
        """Return the station record dict for ``name`` (optionally creating it)."""
        for entry in self.data["stations"]:
            if entry["name"] == name:
                entry.setdefault("lines", [])
                return entry
        if not create:
            raise StationNotFoundError(name)
        entry = {"name": name, "lines": []}
        self.data["stations"].append(entry)
        return entry

    def add_line(self, line_name, station_names, distances):
        """Add a new subway line.

        Args:
            line_name: Name of the new line, e.g. "Line 3".
            station_names: Ordered list of station names on the line. Unknown
                names are created as new stations.
            distances: Distances (meters) between consecutive stations;
                must have ``len(station_names) - 1`` items.

        Raises:
            DataError: If the input is invalid or the line already exists.
        """
        line_name = str(line_name).strip()
        if not line_name:
            raise DataError("Line name must not be empty")
        if line_name in self.all_lines():
            raise DataError(f"Line '{line_name}' already exists")
        stations = [str(s).strip() for s in station_names]
        if len(stations) < 2 or any(not s for s in stations):
            raise DataError("A line needs at least two valid station names")
        if len(set(stations)) != len(stations):
            raise DataError("Station names on a line must be unique")
        if len(distances) != len(stations) - 1:
            raise DataError("Number of distances must equal stations minus one")
        values = [_validate_distance(d) for d in distances]

        for name in stations:
            entry = self._station_entry(name, create=True)
            if line_name not in entry["lines"]:
                entry["lines"].append(line_name)
        for a, b, d in zip(stations, stations[1:], values):
            self.data["connections"].append({"source": a, "dest": b,
                                             "distance": d, "line": line_name})
        self.rebuild()

    def modify_station(self, name, new_name=None, lines=None):
        """Rename a station and/or replace its list of lines.

        Raises:
            StationNotFoundError: If the station does not exist.
            DataError: If the new name is already used.
        """
        if name not in self.station_to_number:
            raise StationNotFoundError(name)
        entry = self._station_entry(name, create=True)
        if new_name is not None:
            new_name = " ".join(str(new_name).split())
            if not new_name:
                raise DataError("New station name must not be empty")
            if new_name != name:
                if new_name in self.station_to_number:
                    raise DataError(f"Station '{new_name}' already exists")
                entry["name"] = new_name
                for conn in self.data["connections"]:
                    if conn["source"] == name:
                        conn["source"] = new_name
                    if conn["dest"] == name:
                        conn["dest"] = new_name
        if lines is not None:
            unique = []
            for line in lines:
                line = str(line).strip()
                if line and line not in unique:
                    unique.append(line)
            entry["lines"] = unique
        self.rebuild()

    def update_distance(self, station_a, station_b, distance, line=None):
        """Update the distance of the connection(s) between two stations.

        Args:
            station_a: Official name of one station.
            station_b: Official name of the other station.
            distance: New distance in meters (positive integer).
            line: Optional line name to restrict the update to one line.

        Returns:
            int: Number of connection records updated.

        Raises:
            DataError: If no matching connection exists or input is invalid.
        """
        for name in (station_a, station_b):
            if name not in self.station_to_number:
                raise StationNotFoundError(name)
        value = _validate_distance(distance)
        pair = {station_a, station_b}
        matched = 0
        for conn in self.data["connections"]:
            if {conn["source"], conn["dest"]} == pair and (line is None or conn["line"] == line):
                conn["distance"] = value
                matched += 1
        if not matched:
            raise DataError(f"No connection between '{station_a}' and '{station_b}'")
        self.rebuild()
        return matched

    def save(self, path=None):
        """Persist the current dataset to JSON (defaults to the bundled data file)."""
        save_subway_data(self.data, path or DATA_FILE_PATH)

    # ------------------------------------------------------------------
    # Integrity checks
    # ------------------------------------------------------------------
    def check_integrity(self):
        """Run all data integrity checks.

        Checks performed:
        - Coverage: representative stations of the main lines are present.
        - Connections: endpoints exist, lines are served by both stations,
          distances are positive integers, no self loops or duplicates.
        - Distance accuracy: distances lie in a plausible range.
        - Connectivity: every station is reachable from the main network.

        Returns:
            IntegrityResult: errors and warnings found.
        """
        result = IntegrityResult()
        all_lines = set(self.all_lines())

        # Coverage of representative stations.
        for line, reps in REPRESENTATIVE_STATIONS.items():
            if line not in all_lines:
                result.warnings.append(f"Coverage: line '{line}' has no records in the dataset")
                continue
            for rep in reps:
                if rep not in self.station_to_number:
                    result.warnings.append(f"Coverage: representative station '{rep}' of {line} is missing")
                elif line not in self.lines_of(rep):
                    result.warnings.append(f"Coverage: station '{rep}' is not recorded on {line}")

        # Connection integrity and distance accuracy.
        seen = set()
        for index, conn in enumerate(self.data["connections"]):
            label = (f"connection #{index} ({conn.get('source')} - "
                     f"{conn.get('dest')}, {conn.get('line')})")
            missing = [k for k in ("source", "dest", "distance", "line") if k not in conn]
            if missing:
                result.errors.append(f"Connection: {label} lacks fields {missing}")
                continue
            src, dst, line = conn["source"], conn["dest"], conn["line"]
            endpoint_ok = True
            for name in (src, dst):
                if name not in self.station_to_number:
                    result.errors.append(f"Connection: station '{name}' in {label} is unknown")
                    endpoint_ok = False
            if not endpoint_ok:
                continue
            if src == dst:
                result.errors.append(f"Connection: {label} is a self loop")
                continue
            distance = conn["distance"]
            if (isinstance(distance, bool) or not isinstance(distance, int)
                    or distance <= 0):
                result.errors.append(f"Distance: {label} has invalid distance {distance!r}")
            elif not MIN_REASONABLE_DISTANCE <= distance <= MAX_REASONABLE_DISTANCE:
                result.warnings.append(f"Distance: {label} has unusual distance {distance} m")
            for name in (src, dst):
                if line not in self.lines_of(name):
                    result.errors.append(f"Connection: station '{name}' is not recorded on line '{line}' ({label})")
            key = (frozenset((src, dst)), line)
            if key in seen:
                result.warnings.append(f"Connection: duplicate record {label}")
            seen.add(key)

        # Connectivity from the best-connected station.
        if self.number_to_name:
            start = max(self.graph.vertices(), key=lambda v: len(self.graph.adj(v)))
            visited = {start}
            queue = deque([start])
            while queue:
                v = queue.popleft()
                for edge in self.graph.adj(v):
                    w = edge.other(v)
                    if w not in visited:
                        visited.add(w)
                        queue.append(w)
            start_name = self.name_of(start)
            for number, name in enumerate(self.number_to_name):
                if number not in visited:
                    result.errors.append(f"Connectivity: station '{name}' is not reachable from '{start_name}'")
        return result
