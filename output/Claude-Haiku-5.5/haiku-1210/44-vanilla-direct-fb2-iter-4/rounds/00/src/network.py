"""Subway network management.

SubwayNetwork owns the station data, assigns station numbers, builds the
weighted undirected Graph, resolves user-entered station names and supports
data updates (adding lines, modifying stations, updating distances).
"""

from models import Edge, Graph


class NetworkError(Exception):
    """Raised for invalid network data or invalid update operations."""


class StationNotFoundError(NetworkError):
    """Raised when a station name does not exist in the network."""


def normalize_station_name(text):
    """Normalize a station name for lenient matching.

    Removes surrounding and inner whitespace, ignores case, and drops a
    trailing '站' (e.g. '西直门站' -> '西直门').
    """
    key = text.strip().replace(" ", "").replace("\u3000", "").casefold()
    if len(key) > 1 and key.endswith("站"):
        key = key[:-1]
    return key


def _require_text(value, what):
    if not isinstance(value, str) or not value.strip():
        raise NetworkError(f"{what} must be a non-empty string")
    return value.strip()


def _unique(items):
    return list(dict.fromkeys(items))


def _connection(source, dest, distance, line):
    if source == dest:
        raise NetworkError(f"connection from '{source}' to itself is not allowed")
    if isinstance(distance, bool) or not isinstance(distance, int):
        raise NetworkError("connection distance must be an integer number of meters")
    return {"source": source, "dest": dest, "distance": distance, "line": line}


class SubwayNetwork:
    """Subway network model built from the subway data dictionary.

    Attributes:
        graph: The Graph (nodes are station numbers).
        station_to_number: dict mapping official station name -> station number.
    """

    def __init__(self, data):
        if not isinstance(data, dict):
            raise NetworkError("network data must be a dict")
        self._station_lines = {}   # station name -> list[line name]
        self._declared = set()     # names listed in the 'stations' section
        self._connections = []     # list of connection dicts
        self.station_to_number = {}
        self._number_to_station = {}
        self._name_index = {}
        self.graph = Graph()
        self._load(data)
        self._rebuild()

    # ------------------------------------------------------------------ loading
    def _load(self, data):
        stations = data.get("stations", [])
        connections = data.get("connections", [])
        if not isinstance(stations, list) or not isinstance(connections, list):
            raise NetworkError("'stations' and 'connections' must be lists")

        for item in stations:
            if not isinstance(item, dict):
                raise NetworkError("each station entry must be an object")
            name = _require_text(item.get("name"), "station name")
            lines = item.get("lines", [])
            if not isinstance(lines, list):
                raise NetworkError(f"lines of station '{name}' must be a list")
            if name in self._station_lines:
                raise NetworkError(f"duplicate station '{name}'")
            self._station_lines[name] = _unique(
                [_require_text(line, "line name") for line in lines])
            self._declared.add(name)

        for item in connections:
            if not isinstance(item, dict):
                raise NetworkError("each connection entry must be an object")
            src = _require_text(item.get("source"), "connection source")
            dst = _require_text(item.get("dest"), "connection dest")
            line = _require_text(item.get("line"), "connection line")
            self._ensure_station(src)
            self._ensure_station(dst)
            self._connections.append(_connection(src, dst, item.get("distance"), line))

    def _ensure_station(self, name):
        if name not in self._station_lines:
            self._station_lines[name] = []

    def _rebuild(self):
        """Recompute station numbers, name index and the graph after any change."""
        self.station_to_number = {name: i for i, name in enumerate(self._station_lines)}
        self._number_to_station = {i: name for name, i in self.station_to_number.items()}
        self._name_index = {}
        for name in self._station_lines:
            self._name_index.setdefault(normalize_station_name(name), name)

        graph = Graph()
        for name, lines in self._station_lines.items():
            number = self.station_to_number[name]
            graph.add_node(number)
            graph.set_station_lines(name, lines)
        for conn in self._connections:
            graph.add_edge(Edge(self.station_to_number[conn["source"]],
                                self.station_to_number[conn["dest"]],
                                conn["distance"], conn["line"]))
        self.graph = graph

    # ------------------------------------------------------------------ queries
    def station_names(self):
        """Return all station names in numbering order."""
        return list(self._station_lines)

    def declared_stations(self):
        """Return the set of station names listed in the station data."""
        return set(self._declared)

    def line_names(self):
        """Return the sorted list of all line names in the network."""
        names = set()
        for lines in self._station_lines.values():
            names.update(lines)
        for conn in self._connections:
            names.add(conn["line"])
        return sorted(names)

    def line_stations(self, line):
        """Return the station names served by ``line`` (connection order first)."""
        ordered = []
        for conn in self._connections:
            if conn["line"] == line:
                ordered.append(conn["source"])
                ordered.append(conn["dest"])
        for name, lines in self._station_lines.items():
            if line in lines:
                ordered.append(name)
        return list(dict.fromkeys(ordered))

    def station_lines(self, name):
        """Return a copy of the line list of a station."""
        if name not in self._station_lines:
            raise StationNotFoundError(f"station '{name}' not found")
        return list(self._station_lines[name])

    def connections(self):
        """Return a copy of the connection records."""
        return [dict(conn) for conn in self._connections]

    def resolve_station(self, text):
        """Map user input to the official station name.

        Raises:
            StationNotFoundError: If no station matches the input.
        """
        if not isinstance(text, str):
            raise StationNotFoundError("station name must be text")
        stripped = text.strip()
        if stripped in self._station_lines:
            return stripped
        official = self._name_index.get(normalize_station_name(stripped))
        if official is None:
            raise StationNotFoundError(f"station '{stripped}' not found")
        return official

    def number_of(self, name):
        """Return the station number of an official station name."""
        if name not in self.station_to_number:
            raise StationNotFoundError(f"station '{name}' not found")
        return self.station_to_number[name]

    def name_of(self, number):
        """Return the official station name of a station number."""
        return self._number_to_station[number]

    # ------------------------------------------------------------------ updates
    def _require_station(self, name):
        name = _require_text(name, "station name")
        if name not in self._station_lines:
            raise StationNotFoundError(f"station '{name}' not found")
        return name

    def add_line(self, line, station_names, distances):
        """Add a new line made of consecutive stations.

        Args:
            line: New line name.
            station_names: Ordered list of station names on the line. Unknown
                stations are created.
            distances: Distances in meters between consecutive stations
                (length must be len(station_names) - 1).
        """
        line = _require_text(line, "line name")
        if line in self.line_names():
            raise NetworkError(f"line '{line}' already exists")
        names = [_require_text(name, "station name") for name in station_names]
        if len(names) < 2:
            raise NetworkError("a line needs at least two stations")
        if len(distances) != len(names) - 1:
            raise NetworkError("one distance is required between consecutive stations")
        for distance in distances:
            if isinstance(distance, bool) or not isinstance(distance, int) or distance <= 0:
                raise NetworkError("distances must be positive integers (meters)")

        for name in names:
            self._ensure_station(name)
            self._declared.add(name)
            if line not in self._station_lines[name]:
                self._station_lines[name].append(line)
        for i, distance in enumerate(distances):
            self._connections.append(_connection(names[i], names[i + 1], distance, line))
        self._rebuild()

    def update_station(self, name, new_name=None, lines=None):
        """Rename a station and/or replace its line list."""
        name = self._require_station(name)
        target = name
        if new_name is not None:
            new_name = _require_text(new_name, "new station name")
            if new_name != name:
                if new_name in self._station_lines:
                    raise NetworkError(f"station '{new_name}' already exists")
                self._station_lines = {
                    (new_name if key == name else key): value
                    for key, value in self._station_lines.items()}
                self._declared = {new_name if n == name else n for n in self._declared}
                for conn in self._connections:
                    if conn["source"] == name:
                        conn["source"] = new_name
                    if conn["dest"] == name:
                        conn["dest"] = new_name
                target = new_name
        if lines is not None:
            if not isinstance(lines, list):
                raise NetworkError("lines must be a list")
            self._station_lines[target] = _unique(
                [_require_text(line, "line name") for line in lines])
        self._rebuild()

    def update_distance(self, src, dst, distance, line=None):
        """Update the distance of the connection(s) between two stations.

        Returns:
            int: Number of connection records updated.
        """
        src = self._require_station(src)
        dst = self._require_station(dst)
        if src == dst:
            raise NetworkError("source and destination must differ")
        if isinstance(distance, bool) or not isinstance(distance, int) or distance <= 0:
            raise NetworkError("distance must be a positive integer (meters)")
        matches = [c for c in self._connections
                   if {c["source"], c["dest"]} == {src, dst}
                   and (line is None or c["line"] == line)]
        if not matches:
            raise NetworkError(f"no connection between '{src}' and '{dst}'")
        for conn in matches:
            conn["distance"] = distance
        self._rebuild()
        return len(matches)
