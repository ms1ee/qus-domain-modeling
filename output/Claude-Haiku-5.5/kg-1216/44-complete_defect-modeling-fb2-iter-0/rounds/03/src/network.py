"""Subway network management.

``SubwayNetwork`` builds the graph model from the dataset, maintains the
station-name <-> station-number mapping, and offers the data update operations
required by the PRD (adding lines, modifying stations, updating distances).
"""
from data_loader import DATA_FILE_PATH, load_subway_data
from errors import DataError, StationNotFoundError
from models import Edge, Graph
from pathfinding import PathfindingConfig, ShortestPath


def _clean(value):
    """Return a stripped string for ``value`` ('' for None)."""
    if value is None:
        return ""
    return str(value).strip()


def _normalize(name):
    """Normalise a name for lenient matching (ignore whitespace and case)."""
    return "".join(str(name).split()).lower()


def _check_distance(value):
    """Validate a distance in meters (positive number) and return it."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise DataError(f"distance must be a number of meters, got {value!r}")
    if value <= 0:
        raise DataError(f"distance must be positive, got {value!r}")
    return value


class SubwayNetwork:
    """The Beijing Subway network: stations, lines, connections and graph.

    Attributes:
        graph: The ``Graph`` holding adjacency lists and station line metadata.
    """

    def __init__(self, data=None, path=DATA_FILE_PATH):
        if data is None:
            data = load_subway_data(path)
        self.graph = Graph()
        self._names = []          # station number -> official name
        self._numbers = {}        # official name -> station number
        self._line_stations = {}  # line name -> ordered list of station names
        self._build(data)

    # ----- construction -------------------------------------------------
    def _build(self, data):
        """Populate the network from a parsed dataset dictionary."""
        for item in data.get("stations", []):
            if not isinstance(item, dict):
                raise DataError("each station entry must be an object")
            name = _clean(item.get("name"))
            if not name:
                raise DataError("station entry without a name")
            self._ensure_station(name)
            for line in item.get("lines", []) or []:
                self._attach_line(name, _clean(line))

        for conn in data.get("connections", []):
            try:
                source = _clean(conn["source"])
                dest = _clean(conn["dest"])
                line = _clean(conn["line"])
                distance = conn["distance"]
            except (KeyError, TypeError) as exc:
                raise DataError(f"malformed connection entry: {conn!r}") from exc
            if not source or not dest or not line:
                raise DataError(f"connection with empty field: {conn!r}")
            distance = _check_distance(distance)
            src = self._ensure_station(source)
            dst = self._ensure_station(dest)
            self._attach_line(source, line)
            self._attach_line(dest, line)
            self.graph.add_edge(Edge(src, dst, distance, line))

    def _ensure_station(self, name):
        """Return the number of station ``name``, creating it if needed."""
        if name in self._numbers:
            return self._numbers[name]
        number = len(self._names)
        self._names.append(name)
        self._numbers[name] = number
        self.graph.add_vertex(number)
        self.graph.set_station_lines(name, [])
        return number

    def _attach_line(self, station_name, line):
        """Record that ``station_name`` is served by ``line``."""
        if not line:
            return
        lines = self.graph.station_lines.setdefault(station_name, [])
        if line not in lines:
            lines.append(line)
        stations = self._line_stations.setdefault(line, [])
        if station_name not in stations:
            stations.append(station_name)

    # ----- lookups ------------------------------------------------------
    @property
    def station_count(self):
        """Number of stations in the network."""
        return len(self._names)

    def station_names(self):
        """Return all official station names in numbering order."""
        return list(self._names)

    def has_station(self, name):
        """Return True if ``name`` is exactly an official station name."""
        return name in self._numbers

    def find_station(self, name):
        """Return the official station name matching ``name`` or None.

        Matching ignores surrounding whitespace, inner whitespace and case.
        """
        if name is None:
            return None
        stripped = _clean(name)
        if stripped in self._numbers:
            return stripped
        key = _normalize(stripped)
        for official in self._names:
            if _normalize(official) == key:
                return official
        return None

    def number_of(self, name):
        """Return the station number of an official station name."""
        if name not in self._numbers:
            raise StationNotFoundError(name)
        return self._numbers[name]

    def name_of(self, number):
        """Return the official name of a station number."""
        return self._names[number]

    def lines_of(self, name):
        """Return a copy of the list of lines serving station ``name``."""
        if name not in self._numbers:
            raise StationNotFoundError(name)
        return list(self.graph.station_lines.get(name, []))

    def is_transfer_station(self, name):
        """Return True if station ``name`` is served by more than one line."""
        return len(self.lines_of(name)) > 1

    def transfer_stations(self):
        """Return the names of all multi-line interchange stations."""
        return [n for n in self._names if len(self.graph.station_lines.get(n, [])) > 1]

    def line_names(self):
        """Return all line names known to the network."""
        return list(self._line_stations.keys())

    def find_line(self, name):
        """Return the official line name matching ``name`` (lenient) or None."""
        if name is None:
            return None
        stripped = _clean(name)
        if stripped in self._line_stations:
            return stripped
        key = _normalize(stripped)
        for line in self._line_stations:
            if _normalize(line) == key:
                return line
        return None

    def stations_of_line(self, line):
        """Return the ordered list of station names served by ``line``."""
        return list(self._line_stations.get(line, []))

    def connections(self):
        """Return all connections (edges) of the network."""
        return self.graph.edges()

    # ----- path queries ---------------------------------------------------
    def shortest_path(self, start_name, end_name, config=None):
        """Create a ``ShortestPath`` computed from the station ``start_name``.

        Args:
            start_name: Official name of the source station.
            end_name: Official name of the target station (validated only).
            config: Optional ``PathfindingConfig``.

        Raises:
            StationNotFoundError: If either station does not exist.
        """
        source = self.number_of(start_name)
        self.number_of(end_name)
        return ShortestPath(self.graph, source, config or PathfindingConfig())

    # ----- data updates ---------------------------------------------------
    def add_line(self, line_name, stations, distances):
        """Add a new line described by an ordered list of stations.

        Args:
            line_name: Name of the new line (must not exist yet).
            stations: Ordered station names. Existing stations are reused as
                interchange points, unknown names create new stations.
            distances: Distances in meters between consecutive stations
                (``len(stations) - 1`` positive numbers).

        Raises:
            DataError: If the input is invalid.
        """
        line = _clean(line_name)
        if not line:
            raise DataError("line name must not be empty")
        if line in self._line_stations:
            raise DataError(f"line '{line}' already exists")
        names = [_clean(s) for s in stations]
        if len(names) < 2:
            raise DataError("a line needs at least two stations")
        if any(not n for n in names):
            raise DataError("station names must not be empty")
        if len(set(names)) != len(names):
            raise DataError("a line must not contain the same station twice")
        if len(distances) != len(names) - 1:
            raise DataError("need exactly one distance per pair of consecutive stations")
        dists = [_check_distance(d) for d in distances]

        numbers = [self._ensure_station(n) for n in names]
        for name in names:
            self._attach_line(name, line)
        for i, dist in enumerate(dists):
            self.graph.add_edge(Edge(numbers[i], numbers[i + 1], dist, line))

    def modify_station(self, name, new_name=None, lines=None):
        """Rename a station and/or replace the lines serving it.

        Args:
            name: Current official name of the station.
            new_name: Optional new name.
            lines: Optional new list of line names.

        Returns:
            The (possibly new) official name of the station.

        Raises:
            StationNotFoundError: If ``name`` does not exist.
            DataError: If the new name is empty or already in use.
        """
        official = self.find_station(name)
        if official is None:
            raise StationNotFoundError(name, "Target")
        number = self._numbers[official]
        target = official

        if new_name is not None:
            new = _clean(new_name)
            if not new:
                raise DataError("new station name must not be empty")
            if new != official:
                if new in self._numbers:
                    raise DataError(f"station '{new}' already exists")
                del self._numbers[official]
                self._numbers[new] = number
                self._names[number] = new
                self.graph.station_lines[new] = self.graph.station_lines.pop(official, [])
                for line, stations in self._line_stations.items():
                    self._line_stations[line] = [new if s == official else s for s in stations]
                target = new

        if lines is not None:
            new_lines = [_clean(l) for l in lines if _clean(l)]
            for line in list(self.graph.station_lines.get(target, [])):
                if line not in new_lines and line in self._line_stations:
                    self._line_stations[line] = [s for s in self._line_stations[line] if s != target]
            self.graph.station_lines[target] = []
            for line in new_lines:
                self._attach_line(target, line)
        return target

    def update_distance(self, name_a, name_b, distance, line=None):
        """Update the distance of the connection(s) between two stations.

        Args:
            name_a: Official name of the first station.
            name_b: Official name of the second station.
            distance: New distance in meters.
            line: Optional line restricting which connection is updated.

        Returns:
            The number of connections updated.

        Raises:
            StationNotFoundError: If a station does not exist.
            DataError: If the distance is invalid or no connection exists.
        """
        a = self.number_of(name_a)
        b = self.number_of(name_b)
        value = _check_distance(distance)
        edges = self.graph.find_edges(a, b, line)
        if not edges:
            raise DataError(f"no connection between '{name_a}' and '{name_b}'")
        for edge in edges:
            edge.distance = value
        return len(edges)
