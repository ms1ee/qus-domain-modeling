"""Subway network model: station registry, line registry and data management.

This module converts the raw dataset (see data_loader) into a Graph with
integer station numbers, provides name standardisation, data update
operations and the data integrity checks used by ``--check_data``.
"""

from collections import deque

from data_loader import DATA_FILE_PATH, load_subway_data
from models import Edge, Graph


class NetworkError(Exception):
    """Raised when a network construction, update or lookup is invalid."""


def _normalize(name):
    """Normalise a station name for lenient matching (case and spaces ignored)."""
    return "".join(str(name).split()).casefold()


def _validate_distance(value):
    """Convert a distance to a positive integer number of meters."""
    try:
        distance = int(value)
    except (TypeError, ValueError) as exc:
        raise NetworkError(f"Invalid distance: {value!r}") from exc
    if distance <= 0:
        raise NetworkError(f"Distance must be a positive number of meters: {value!r}")
    return distance


class SubwayNetwork:
    """In-memory model of the Beijing Subway network.

    Attributes:
        station_to_number: dict mapping official station name -> station number.
        number_to_station: list mapping station number -> station name.
        graph: Graph instance holding adjacency lists and station lines.
        line_stations: dict mapping line name -> ordered list of station names.
    """

    # Main lines that the dataset is expected to cover.
    EXPECTED_LINES = (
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

    # Plausible range for a single inter-station distance (meters).
    MIN_DISTANCE_M = 100
    MAX_DISTANCE_M = 10000

    def __init__(self, data):
        """Build the network from a dataset dict.

        Args:
            data: dict with "stations" and "connections" lists.

        Raises:
            NetworkError: if the dataset is malformed.
        """
        if not isinstance(data, dict):
            raise NetworkError("Network data must be a dictionary")
        self.station_to_number = {}
        self.number_to_station = []
        self.graph = Graph()
        self.line_stations = {}
        self._connections = []      # raw connection records using station names
        self._norm_index = {}       # normalised name -> list of official names
        self._duplicate_names = []  # station names that appeared more than once
        self._build(data)

    @classmethod
    def from_file(cls, path=DATA_FILE_PATH):
        """Create a network by loading the dataset from a JSON file."""
        return cls(load_subway_data(path))

    # ----- construction ---------------------------------------------------
    def _build(self, data):
        try:
            for entry in data.get("stations", []):
                name = str(entry.get("name", "")).strip()
                if not name:
                    continue
                lines = [str(line).strip() for line in entry.get("lines", [])]
                if name in self.station_to_number:
                    self._duplicate_names.append(name)
                    self._merge_lines(name, lines)
                    continue
                self._add_station(name, lines)

            for conn in data.get("connections", []):
                src = str(conn["source"]).strip()
                dst = str(conn["dest"]).strip()
                line = str(conn["line"]).strip()
                distance = int(conn["distance"])
                for name in (src, dst):
                    if name not in self.station_to_number:
                        self._add_station(name, [])
                s = self.station_to_number[src]
                d = self.station_to_number[dst]
                self.graph.add_edge(Edge(s, d, distance, line))
                self._connections.append(
                    {"source": src, "dest": dst, "distance": distance, "line": line}
                )
                self._register_line_station(line, src)
                self._register_line_station(line, dst)
        except (KeyError, TypeError, ValueError, AttributeError) as exc:
            raise NetworkError(f"Malformed subway data: {exc}") from exc

    def _add_station(self, name, lines):
        """Create a new station with the next free station number."""
        number = len(self.number_to_station)
        self.number_to_station.append(name)
        self.station_to_number[name] = number
        self._norm_index.setdefault(_normalize(name), []).append(name)
        self.graph.add_vertex(number)
        self.graph.set_station_lines(name, lines)
        return number

    def _merge_lines(self, name, lines):
        """Merge additional line affiliations into an existing station."""
        current = list(self.graph.station_lines.get(name, []))
        for line in lines:
            if line not in current:
                current.append(line)
        self.graph.set_station_lines(name, current)

    def _register_line_station(self, line, name):
        """Record that a station is served by a line (keeps insertion order)."""
        stations = self.line_stations.setdefault(line, [])
        if name not in stations:
            stations.append(name)

    # ----- lookups --------------------------------------------------------
    def station_count(self):
        """Return the number of stations."""
        return len(self.number_to_station)

    def has_station(self, name):
        """Return True if the exact official name exists."""
        return name in self.station_to_number

    def standard_name(self, name):
        """Map user input to the official station name.

        Exact matches win; otherwise a case- and whitespace-insensitive match
        is accepted if it is unambiguous.

        Returns:
            str or None: the official name, or None if no unique match exists.
        """
        if name is None:
            return None
        key = str(name).strip()
        if key in self.station_to_number:
            return key
        candidates = self._norm_index.get(_normalize(key), [])
        return candidates[0] if len(candidates) == 1 else None

    def number_of(self, name):
        """Return the station number for an official name, or None."""
        return self.station_to_number.get(name)

    def name_of(self, number):
        """Return the official name for a station number."""
        return self.number_to_station[number]

    def lines_of(self, name):
        """Return a copy of the list of lines serving a station."""
        return list(self.graph.station_lines.get(name, []))

    def line_names(self):
        """Return the names of all lines known to the network."""
        return list(self.line_stations.keys())

    def transfer_stations(self):
        """Return names of stations served by more than one line."""
        return [
            name
            for name in self.number_to_station
            if len(self.graph.station_lines.get(name, [])) > 1
        ]

    # ----- data management ------------------------------------------------
    def add_line(self, line_name, station_names, distances):
        """Add a new line described by an ordered station list.

        Args:
            line_name: name of the new line; must not already exist.
            station_names: ordered list of station names (at least two).
                Unknown stations are created; known ones gain the new line.
            distances: distances in meters between consecutive stations
                (length must be len(station_names) - 1).

        Raises:
            NetworkError: if the input is invalid.
        """
        line_name = str(line_name).strip()
        if not line_name:
            raise NetworkError("Line name must not be empty")
        if line_name in self.line_stations:
            raise NetworkError(f"Line '{line_name}' already exists")
        names = [str(n).strip() for n in station_names]
        if len(names) < 2:
            raise NetworkError("A new line needs at least two stations")
        if len(set(names)) != len(names):
            raise NetworkError("Stations on a line must be unique")
        if len(distances) != len(names) - 1:
            raise NetworkError("Number of distances must be one less than the number of stations")
        values = [_validate_distance(d) for d in distances]

        for name in names:
            if name not in self.station_to_number:
                self._add_station(name, [line_name])
            else:
                current = self.lines_of(name)
                if line_name not in current:
                    current.append(line_name)
                    self.graph.set_station_lines(name, current)

        for i, distance in enumerate(values):
            src, dst = names[i], names[i + 1]
            self.graph.add_edge(
                Edge(self.station_to_number[src], self.station_to_number[dst], distance, line_name)
            )
            self._connections.append(
                {"source": src, "dest": dst, "distance": distance, "line": line_name}
            )
        for name in names:
            self._register_line_station(line_name, name)

    def modify_station(self, name, new_name=None, lines=None):
        """Rename a station and/or replace its line affiliation.

        Args:
            name: current official station name.
            new_name: optional new official name.
            lines: optional new list of line names for the station.

        Returns:
            str: the (possibly new) station name.

        Raises:
            NetworkError: if the station does not exist or the new name is taken.
        """
        if name not in self.station_to_number:
            raise NetworkError(f"Station '{name}' does not exist")
        number = self.station_to_number[name]

        if new_name is not None:
            new_name = str(new_name).strip()
            if not new_name:
                raise NetworkError("New station name must not be empty")
            if new_name != name:
                if new_name in self.station_to_number:
                    raise NetworkError(f"Station '{new_name}' already exists")
                del self.station_to_number[name]
                self.station_to_number[new_name] = number
                self.number_to_station[number] = new_name

                old_key = _normalize(name)
                bucket = self._norm_index.get(old_key, [])
                if name in bucket:
                    bucket.remove(name)
                if not bucket:
                    self._norm_index.pop(old_key, None)
                self._norm_index.setdefault(_normalize(new_name), []).append(new_name)

                current_lines = self.graph.station_lines.pop(name, [])
                self.graph.station_lines[new_name] = current_lines
                for stations in self.line_stations.values():
                    for i, station in enumerate(stations):
                        if station == name:
                            stations[i] = new_name
                for rec in self._connections:
                    if rec["source"] == name:
                        rec["source"] = new_name
                    if rec["dest"] == name:
                        rec["dest"] = new_name
                name = new_name

        if lines is not None:
            self.graph.set_station_lines(name, [str(line).strip() for line in lines])
        return name

    def update_distance(self, source, dest, distance, line=None):
        """Update the distance of the connection between two adjacent stations.

        Returns:
            int: number of connections updated.

        Raises:
            NetworkError: if the stations are unknown, the distance is invalid,
                or no matching connection exists.
        """
        s = self.number_of(source)
        d = self.number_of(dest)
        if s is None or d is None:
            raise NetworkError("Both stations must exist to update a distance")
        value = _validate_distance(distance)
        count = self.graph.set_distance(s, d, value, line)
        if count == 0:
            raise NetworkError(f"No connection between '{source}' and '{dest}'")
        for rec in self._connections:
            same = rec["source"] == source and rec["dest"] == dest
            reverse = rec["source"] == dest and rec["dest"] == source
            if (same or reverse) and (line is None or rec["line"] == line):
                rec["distance"] = value
        return count

    # ----- integrity checks -----------------------------------------------
    def check_integrity(self):
        """Run data integrity checks.

        Checks performed:
            1. Coverage of the main lines and station data completeness.
            2. Connection integrity (endpoints, line membership, duplicates).
            3. Distance accuracy (plausible range).
            4. Network connectivity.

        Returns:
            list[str]: human-readable problem descriptions (empty if none).
        """
        problems = []

        # 1. Coverage
        if not self.number_to_station:
            problems.append("Station data: no stations loaded")
        for line in self.EXPECTED_LINES:
            stations = self.line_stations.get(line, [])
            if not stations:
                problems.append(f"Coverage: main line '{line}' is not present in the dataset")
            elif len(stations) < 2:
                problems.append(f"Coverage: main line '{line}' has fewer than two stations")
        for name in self._duplicate_names:
            problems.append(f"Station data: duplicate station entry '{name}'")
        for name in self.number_to_station:
            if not self.graph.station_lines.get(name):
                problems.append(f"Station data: station '{name}' has no line affiliation")

        # 2. Connection integrity
        seen = set()
        for rec in self._connections:
            src, dst, line = rec["source"], rec["dest"], rec["line"]
            if src == dst:
                problems.append(f"Connection: self-loop at '{src}' on '{line}'")
            for name in (src, dst):
                if line not in self.graph.station_lines.get(name, []):
                    problems.append(
                        f"Connection: station '{name}' is not registered on line '{line}'"
                    )
            key = (min(src, dst), max(src, dst), line)
            if key in seen:
                problems.append(f"Connection: duplicate connection '{src}' - '{dst}' on '{line}'")
            seen.add(key)

        # 3. Distance accuracy
        for rec in self._connections:
            distance = rec["distance"]
            if not (self.MIN_DISTANCE_M <= distance <= self.MAX_DISTANCE_M):
                problems.append(
                    f"Distance: '{rec['source']}' - '{rec['dest']}' ({rec['line']}) is "
                    f"{distance} m, outside the plausible range "
                    f"{self.MIN_DISTANCE_M}-{self.MAX_DISTANCE_M} m"
                )

        # 4. Connectivity
        if self.number_to_station:
            visited = {0}
            queue = deque([0])
            while queue:
                v = queue.popleft()
                for edge in self.graph.adjacent(v):
                    if edge.dest not in visited:
                        visited.add(edge.dest)
                        queue.append(edge.dest)
            unreachable = [
                self.number_to_station[i]
                for i in range(len(self.number_to_station))
                if i not in visited
            ]
            if unreachable:
                problems.append(
                    "Connectivity: stations not reachable from "
                    f"'{self.number_to_station[0]}': {', '.join(unreachable)}"
                )

        return problems
