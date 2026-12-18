"""Subway network model: builds the graph from the dataset and supports updates."""
import difflib
import math
import re

from data_loader import DATA_FILE_PATH, load_subway_data
from models import Edge, Graph

STATION_SUFFIX = "站"
_WHITESPACE_RE = re.compile(r"\s+")


class StationNotFoundError(LookupError):
    """Raised when a station name cannot be matched to an official station."""

    def __init__(self, name, suggestions=()):
        self.name = name
        self.suggestions = list(suggestions)
        super().__init__(f"Station '{name}' does not exist, please check the station name")


class LineNotFoundError(LookupError):
    """Raised when a line name cannot be matched to an official line."""


class NetworkUpdateError(ValueError):
    """Raised when a data update request is invalid."""


def normalize_name(name):
    """Standardize a station or line name for matching.

    Removes whitespace, ignores case and a trailing station suffix character.
    """
    text = _WHITESPACE_RE.sub("", str(name)).casefold()
    if len(text) > 1 and text.endswith(STATION_SUFFIX):
        text = text[:-1]
    return text


def _clean(value):
    """Convert a raw value to a whitespace-normalized string."""
    if value is None:
        return ""
    return " ".join(str(value).split())


def _clean_list(values):
    """Clean a list of raw values and drop empty entries."""
    if not isinstance(values, list):
        return []
    return [text for text in (_clean(v) for v in values) if text]


def _unique(items):
    """Remove duplicates from a list while keeping order."""
    return list(dict.fromkeys(items))


class SubwayNetwork:
    """In-memory subway network: stations, lines, connections and the graph.

    Station numbers are assigned in dataset order (0..n-1) and are used as
    graph vertices. ``self.warnings`` lists problems tolerated while loading.
    """

    def __init__(self, data):
        if not isinstance(data, dict):
            raise NetworkUpdateError("Network data must be a dict")
        self._stations = {}        # official name -> list of line names
        self._connections = []     # list of dicts: source, dest, distance, line
        self._number_of = {}       # name -> station number
        self._name_index = {}      # normalized name -> list of official names
        self.warnings = []
        self.graph = Graph()
        self._load(data)
        self._build_graph()

    @classmethod
    def from_file(cls, path=DATA_FILE_PATH):
        """Create a network from the dataset file."""
        return cls(load_subway_data(path))

    # ------------------------------------------------------------------
    # Loading and graph construction
    # ------------------------------------------------------------------
    def _load(self, data):
        for item in data.get("stations", []):
            if not isinstance(item, dict):
                self.warnings.append("Skipped a station entry that is not an object")
                continue
            name = _clean(item.get("name"))
            if not name:
                self.warnings.append("Skipped a station entry without a name")
                continue
            lines = _clean_list(item.get("lines"))
            if name in self._stations:
                self.warnings.append(f"Duplicate station entry '{name}' was merged")
                lines = self._stations[name] + lines
            self._stations[name] = _unique(lines)

        for item in data.get("connections", []):
            if not isinstance(item, dict):
                self.warnings.append("Skipped a connection entry that is not an object")
                continue
            source = _clean(item.get("source"))
            dest = _clean(item.get("dest"))
            line = _clean(item.get("line"))
            distance = item.get("distance")
            if not source or not dest or not line:
                self.warnings.append("Skipped a connection with missing fields")
                continue
            if source == dest:
                self.warnings.append(f"Skipped a self-loop connection at '{source}'")
                continue
            if (isinstance(distance, bool) or not isinstance(distance, (int, float))
                    or not math.isfinite(distance) or distance <= 0):
                self.warnings.append(f"Skipped connection {source}-{dest} with invalid distance")
                continue
            self._connections.append({
                "source": source,
                "dest": dest,
                "distance": distance,
                "line": line,
            })
        self._merge_connection_lines()

    def _merge_connection_lines(self):
        """Make sure every connection's endpoints list the connection's line."""
        for conn in self._connections:
            for name in (conn["source"], conn["dest"]):
                if name not in self._stations:
                    self._stations[name] = []
                    self.warnings.append(f"Station '{name}' used by a connection was added")
                if conn["line"] not in self._stations[name]:
                    self._stations[name].append(conn["line"])

    def _build_graph(self):
        """(Re)build the graph and lookup tables from the current data."""
        self.graph = Graph()
        self._number_of = {}
        self._name_index = {}
        for number, name in enumerate(self._stations):
            self._number_of[name] = number
            self.graph.add_station(name, number)
            self.graph.set_station_lines(name, self._stations[name])
            self._name_index.setdefault(normalize_name(name), []).append(name)
        for conn in self._connections:
            self.graph.add_edge(Edge(
                self._number_of[conn["source"]],
                self._number_of[conn["dest"]],
                conn["distance"],
                conn["line"],
            ))

    def _rebuild(self):
        self._merge_connection_lines()
        self._build_graph()

    # ------------------------------------------------------------------
    # Queries
    # ------------------------------------------------------------------
    def station_names(self):
        """Return all official station names."""
        return list(self._stations)

    def has_station(self, name):
        """True if the exact official name exists."""
        return name in self._stations

    def resolve_station(self, query):
        """Map user input to an official station name.

        Matching is exact first, then normalized (case, spaces, suffix).

        Raises:
            StationNotFoundError: with close-match suggestions when unmatched.
        """
        text = _clean(query)
        if not text:
            raise StationNotFoundError(text)
        if text in self._stations:
            return text
        matches = self._name_index.get(normalize_name(text))
        if matches:
            return matches[0]
        suggestions = difflib.get_close_matches(text, list(self._stations), n=3, cutoff=0.5)
        raise StationNotFoundError(text, suggestions)

    def station_number(self, name):
        """Return the station number of an official name."""
        number = self._number_of.get(name)
        if number is None:
            raise StationNotFoundError(name)
        return number

    def station_name(self, number):
        """Return the official name of a station number."""
        return self.graph.get_station_name(number)

    def lines(self):
        """Return the sorted list of all line names."""
        found = set()
        for line_list in self._stations.values():
            found.update(line_list)
        for conn in self._connections:
            found.add(conn["line"])
        return sorted(found)

    def resolve_line(self, query):
        """Map user input to an official line name (normalized matching)."""
        text = _clean(query)
        key = normalize_name(text)
        for line in self.lines():
            if normalize_name(line) == key:
                return line
        raise LineNotFoundError(f"Line '{text}' does not exist, please check the line name")

    def stations_on_line(self, line):
        """Return official station names served by ``line``."""
        return [name for name, lines in self._stations.items() if line in lines]

    def lines_of(self, station):
        """Return the line names serving an official station name."""
        if station not in self._stations:
            raise StationNotFoundError(station)
        return list(self._stations[station])

    def transfer_stations(self):
        """Return the official names of stations served by more than one line."""
        return [name for name, lines in self._stations.items() if len(lines) > 1]

    def connections(self):
        """Return copies of all connection records."""
        return [dict(conn) for conn in self._connections]

    def to_data(self):
        """Export the current network in the dataset schema."""
        return {
            "stations": [{"name": name, "lines": list(lines)} for name, lines in self._stations.items()],
            "connections": self.connections(),
        }

    # ------------------------------------------------------------------
    # Data update operations
    # ------------------------------------------------------------------
    def _canonical(self, name):
        """Return the official name when it exists, otherwise the cleaned input."""
        try:
            return self.resolve_station(name)
        except StationNotFoundError:
            return _clean(name)

    def add_line(self, line_name, station_sequence, distances):
        """Add a new line described by its ordered stations and segment distances.

        Unknown stations are created. ``distances`` must hold one value (meters)
        per consecutive station pair.

        Raises:
            NetworkUpdateError: if the request is invalid.
        """
        line = _clean(line_name)
        if not line:
            raise NetworkUpdateError("Line name must not be empty")
        if normalize_name(line) in {normalize_name(existing) for existing in self.lines()}:
            raise NetworkUpdateError(f"Line '{line}' already exists")
        sequence = [self._canonical(name) for name in station_sequence]
        if len(sequence) < 2:
            raise NetworkUpdateError("A line needs at least two stations")
        if any(not name for name in sequence):
            raise NetworkUpdateError("Station names must not be empty")
        if len(set(sequence)) != len(sequence):
            raise NetworkUpdateError("A line cannot visit the same station twice")
        if len(distances) != len(sequence) - 1:
            raise NetworkUpdateError("Expected one distance per consecutive station pair")
        for value in distances:
            if (isinstance(value, bool) or not isinstance(value, (int, float))
                    or not math.isfinite(value) or value <= 0):
                raise NetworkUpdateError("Distances must be positive numbers of meters")

        for name in sequence:
            if name not in self._stations:
                self._stations[name] = []
            if line not in self._stations[name]:
                self._stations[name].append(line)
        for index, distance in enumerate(distances):
            self._connections.append({
                "source": sequence[index],
                "dest": sequence[index + 1],
                "distance": distance,
                "line": line,
            })
        self._rebuild()
        return line

    def modify_station(self, name, new_name=None, lines=None):
        """Rename a station and/or replace its list of lines.

        Returns:
            the station's final official name.

        Raises:
            StationNotFoundError, NetworkUpdateError: on invalid requests.
        """
        official = self.resolve_station(name)
        final_name = official
        if new_name is not None and _clean(new_name) and _clean(new_name) != official:
            target = _clean(new_name)
            if target in self._stations:
                raise NetworkUpdateError(f"Station '{target}' already exists")
            self._stations = {
                (target if key == official else key): value
                for key, value in self._stations.items()
            }
            for conn in self._connections:
                if conn["source"] == official:
                    conn["source"] = target
                if conn["dest"] == official:
                    conn["dest"] = target
            final_name = target
        if lines is not None:
            cleaned = _unique(_clean_list(list(lines)))
            if not cleaned:
                raise NetworkUpdateError("A station must belong to at least one line")
            self._stations[final_name] = cleaned
        self._rebuild()
        return final_name

    def update_distance(self, name_a, name_b, distance, line=None):
        """Update the distance of the connection(s) between two adjacent stations.

        Returns:
            the number of updated connections.

        Raises:
            NetworkUpdateError: if no matching connection exists or the value is invalid.
        """
        if (isinstance(distance, bool) or not isinstance(distance, (int, float))
                or not math.isfinite(distance) or distance <= 0):
            raise NetworkUpdateError("Distance must be a positive number of meters")
        a = self.resolve_station(name_a)
        b = self.resolve_station(name_b)
        line_key = normalize_name(line) if line else None
        updated = 0
        for conn in self._connections:
            same_pair = {conn["source"], conn["dest"]} == {a, b}
            line_ok = line_key is None or normalize_name(conn["line"]) == line_key
            if same_pair and line_ok:
                conn["distance"] = distance
                updated += 1
        if updated == 0:
            raise NetworkUpdateError(f"No connection found between '{a}' and '{b}'")
        self._rebuild()
        return updated
