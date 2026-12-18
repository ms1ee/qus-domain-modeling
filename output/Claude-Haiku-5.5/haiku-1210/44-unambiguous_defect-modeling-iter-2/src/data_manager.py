"""Management of the subway network data: loading, graph construction and updates.

The DataManager owns the Graph, assigns integer numbers to stations, resolves
user-supplied station and line names to canonical names, and supports data
updates (adding lines, modifying stations, updating distances).
"""

import math
from datetime import datetime

from data_loader import DATA_FILE_PATH, DataLoadError, load_subway_data
from models import Edge, Graph


def _normalize(text) -> str:
    """Normalize a name for matching: remove all whitespace and ignore case."""
    return "".join(str(text).split()).casefold()


def _validate_distance(value) -> float:
    """Ensure a distance is a finite positive number and return it as float."""
    try:
        distance = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"invalid distance: {value!r}") from exc
    if not math.isfinite(distance) or distance <= 0:
        raise ValueError(f"distance must be a positive number, got {value!r}")
    return distance


class DataManager:
    """Loads and maintains the subway network.

    Attributes:
        source_file: Path of the JSON data file.
        last_loaded_at: Datetime of the last successful load (or None).
        graph: The weighted undirected Graph of stations.
        station_to_number: Mapping station name -> station number.
        number_to_station: Mapping station number -> station name.
        lines: Mapping line name -> ordered list of station names on the line.
    """

    STATION_SUFFIXES = ("站", "station")

    def __init__(self, source_file: str = DATA_FILE_PATH) -> None:
        self.source_file = source_file
        self.last_loaded_at = None
        self.graph = Graph()
        self.station_to_number = {}
        self.number_to_station = {}
        self.lines = {}
        self._station_index = {}
        self._line_index = {}
        self._next_number = 0

    # ----- loading --------------------------------------------------------
    def _reset(self) -> None:
        self.graph = Graph()
        self.station_to_number = {}
        self.number_to_station = {}
        self.lines = {}
        self._station_index = {}
        self._line_index = {}
        self._next_number = 0

    def load(self) -> None:
        """Load the dataset file and build the network graph.

        Raises:
            DataLoadError: If the file is unreadable or malformed.
        """
        data = load_subway_data(self.source_file)
        stations = data.get("stations", [])
        connections = data.get("connections", [])
        if not isinstance(stations, list) or not isinstance(connections, list):
            raise DataLoadError("'stations' and 'connections' must be lists")

        self._reset()
        try:
            for item in stations:
                name = str(item["name"])
                lines = [str(line) for line in item.get("lines", [])]
                self.register_station(name, lines)
        except (KeyError, TypeError, AttributeError, ValueError) as exc:
            raise DataLoadError(f"malformed station record: {exc}") from exc

        try:
            for item in connections:
                src = str(item["source"])
                dst = str(item["dest"])
                line = str(item["line"]).strip()
                distance = _validate_distance(item["distance"])
                a = self.register_station(src, [line])
                b = self.register_station(dst, [line])
                self.graph.add_edge(Edge(a, b, distance, line))
                self._append_line_station(line, self.number_to_station[a])
                self._append_line_station(line, self.number_to_station[b])
        except (KeyError, TypeError, AttributeError, ValueError) as exc:
            raise DataLoadError(f"malformed connection record: {exc}") from exc

        self.last_loaded_at = datetime.now()

    # ----- lookups --------------------------------------------------------
    def find_station(self, name):
        """Return the canonical station name matching ``name``, or None.

        Matching ignores whitespace and case, and tolerates a trailing station
        suffix such as '站' or 'Station'.
        """
        key = _normalize(name)
        if not key:
            return None
        if key in self._station_index:
            return self._station_index[key]
        for suffix in self.STATION_SUFFIXES:
            if key.endswith(suffix) and key[: -len(suffix)] in self._station_index:
                return self._station_index[key[: -len(suffix)]]
            if (key + suffix) in self._station_index:
                return self._station_index[key + suffix]
        return None

    def find_line(self, name):
        """Return the canonical line name matching ``name``, or None."""
        key = _normalize(name)
        if not key:
            return None
        return self._line_index.get(key)

    def station_number(self, name: str) -> int:
        """Return the number of a canonical station name."""
        return self.station_to_number[name]

    def station_name(self, number: int) -> str:
        """Return the name of a station number."""
        return self.number_to_station[number]

    def station_names(self):
        """Return all station names sorted alphabetically."""
        return sorted(self.station_to_number.keys())

    def line_names(self):
        """Return all line names sorted alphabetically."""
        return sorted(self.lines.keys())

    def lines_of(self, station_name: str):
        """Return the lines serving a canonical station name."""
        return self.graph.lines_of(station_name)

    # ----- registration helpers ------------------------------------------
    def _ensure_line(self, line: str) -> None:
        if line not in self.lines:
            self.lines[line] = []
            self._line_index[_normalize(line)] = line

    def _append_line_station(self, line: str, station: str) -> None:
        self._ensure_line(line)
        if station not in self.lines[line]:
            self.lines[line].append(station)

    def register_station(self, name, lines=()) -> int:
        """Create a station if it does not exist, merge lines, and return its number."""
        clean = str(name).strip()
        if not clean:
            raise ValueError("station name must not be empty")
        canonical = self.find_station(clean)
        if canonical is None:
            canonical = clean
            number = self._next_number
            self._next_number += 1
            self.station_to_number[canonical] = number
            self.number_to_station[number] = canonical
            self._station_index[_normalize(canonical)] = canonical
            self.graph.add_vertex(number)
            self.graph.set_station_lines(canonical, [])
        number = self.station_to_number[canonical]
        merged = self.graph.lines_of(canonical)
        for line in lines:
            line = str(line).strip()
            if not line:
                continue
            self._ensure_line(line)
            if line not in merged:
                merged.append(line)
        self.graph.set_station_lines(canonical, merged)
        return number

    # ----- updates --------------------------------------------------------
    def add_line(self, line_name: str, station_names, distances) -> None:
        """Add a new line as an ordered station sequence with consecutive distances.

        Args:
            line_name: Name of the new line (must not exist yet).
            station_names: Ordered list of at least two station names. Unknown
                stations are created.
            distances: Distances in meters between consecutive stations
                (length must be len(station_names) - 1).

        Raises:
            ValueError: If the input is invalid.
        """
        line = str(line_name).strip()
        if not line:
            raise ValueError("line name must not be empty")
        if self.find_line(line) is not None:
            raise ValueError(f"line '{line}' already exists")
        names = [str(n).strip() for n in station_names]
        if len(names) < 2:
            raise ValueError("a line needs at least two stations")
        if len(distances) != len(names) - 1:
            raise ValueError("number of distances must be one less than number of stations")
        keys = [_normalize(n) for n in names]
        if len(set(keys)) != len(keys):
            raise ValueError("duplicate station names in line sequence")
        dists = [_validate_distance(d) for d in distances]

        self._ensure_line(line)
        previous = None
        for index, name in enumerate(names):
            number = self.register_station(name, [line])
            self._append_line_station(line, self.number_to_station[number])
            if previous is not None:
                self.graph.add_edge(Edge(previous, number, dists[index - 1], line))
            previous = number

    def modify_station(self, name, new_name=None, lines=None) -> str:
        """Rename a station and/or replace the lines serving it.

        Returns:
            The canonical name of the station after modification.

        Raises:
            ValueError: If the station does not exist, the new name is taken,
                or the new line list is empty.
        """
        canonical = self.find_station(name)
        if canonical is None:
            raise ValueError(f"station '{name}' does not exist")
        number = self.station_to_number[canonical]

        target = str(new_name).strip() if new_name is not None else ""
        if target and target != canonical:
            if self.find_station(target) is not None:
                raise ValueError(f"station '{target}' already exists")
            current_lines = self.graph.lines_of(canonical)
            del self.station_to_number[canonical]
            self._station_index.pop(_normalize(canonical), None)
            self.station_to_number[target] = number
            self.number_to_station[number] = target
            self._station_index[_normalize(target)] = target
            self.graph.station_lines.pop(canonical, None)
            self.graph.set_station_lines(target, current_lines)
            for members in self.lines.values():
                members[:] = [target if s == canonical else s for s in members]
            canonical = target

        if lines is not None:
            new_lines = []
            for line in lines:
                line = str(line).strip()
                if line and line not in new_lines:
                    new_lines.append(line)
            if not new_lines:
                raise ValueError("a station must belong to at least one line")
            for line in new_lines:
                self._append_line_station(line, canonical)
            self.graph.set_station_lines(canonical, new_lines)
        return canonical

    def update_distance(self, name_a: str, name_b: str, meters, line=None) -> int:
        """Update the distance between two directly connected stations.

        Returns:
            The number of edges updated.

        Raises:
            ValueError: If stations are unknown, not connected, or the distance is invalid.
        """
        a_name = self.find_station(name_a)
        b_name = self.find_station(name_b)
        if a_name is None:
            raise ValueError(f"station '{name_a}' does not exist")
        if b_name is None:
            raise ValueError(f"station '{name_b}' does not exist")
        distance = _validate_distance(meters)
        edges = self.graph.edges_between(self.station_number(a_name), self.station_number(b_name))
        if line is not None:
            canonical_line = self.find_line(line)
            edges = [e for e in edges if e.line == (canonical_line or line)]
        if not edges:
            raise ValueError(f"no direct connection between '{a_name}' and '{b_name}'")
        for edge in edges:
            edge.distance = distance
        return len(edges)
