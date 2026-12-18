"""Domain models: edges, weighted undirected graph, stations, lines and the subway network."""


class DataFormatError(ValueError):
    """Raised when the subway dataset contains malformed records."""


def normalize_name(text):
    """Return a canonical form of a station or line name used for matching user input.

    Whitespace is removed, letters are lower-cased and a trailing Chinese character
    for "station" (站) is dropped, so that e.g. "Xi Zhi Men" and "xizhimen站" match.
    """
    key = "".join(str(text).split()).lower()
    if key.endswith("站"):
        key = key[:-1]
    return key


class Edge:
    """A connection between two stations (station numbers) on a given line.

    Attributes:
        source: Station number of the origin.
        dest: Station number of the destination.
        distance: Physical distance in meters (also used as the edge weight).
        line: Name of the subway line that serves this connection.
    """

    __slots__ = ("source", "dest", "distance", "line")

    def __init__(self, source, dest, distance, line):
        self.source = source
        self.dest = dest
        self.distance = float(distance)
        self.line = line

    @property
    def weight(self):
        """Edge weight used by shortest-path algorithms (equal to the distance in meters)."""
        return self.distance

    def __repr__(self):
        return f"Edge({self.source}->{self.dest}, {self.distance}m, {self.line!r})"


class Graph:
    """Weighted undirected graph of stations.

    Station numbers are assigned by the caller (see ``SubwayNetwork``). The graph keeps
    adjacency lists keyed by station number and a name-based mapping of station lines.

    Attributes:
        station_lines: dict mapping station name -> list of line names.
        station_to_number: dict mapping station name -> station number.
        number_to_station: dict mapping station number -> station name.
    """

    def __init__(self):
        self._adjacency = {}
        self._edge_count = 0
        self.station_lines = {}
        self.station_to_number = {}
        self.number_to_station = {}

    @property
    def node_count(self):
        """Number of stations (nodes) in the graph."""
        return len(self._adjacency)

    @property
    def edge_count(self):
        """Number of undirected edges that were added to the graph."""
        return self._edge_count

    def register_station(self, name, number):
        """Register a station name with its caller-assigned number and create its node."""
        existing_number = self.station_to_number.get(name)
        if existing_number is not None and existing_number != number:
            raise ValueError(f"station '{name}' is already registered with number {existing_number}")
        existing_name = self.number_to_station.get(number)
        if existing_name is not None and existing_name != name:
            raise ValueError(f"station number {number} is already used by '{existing_name}'")
        self.station_to_number[name] = number
        self.number_to_station[number] = name
        self._adjacency.setdefault(number, [])
        self.station_lines.setdefault(name, [])

    def set_station_lines(self, station_name, lines):
        """Set the list of lines serving a station (identified by name)."""
        self.station_lines[station_name] = list(lines)

    def rename_station(self, old_name, new_name):
        """Rename a registered station while keeping its number and edges."""
        number = self.station_to_number.pop(old_name)
        self.station_to_number[new_name] = number
        self.number_to_station[number] = new_name
        self.station_lines[new_name] = self.station_lines.pop(old_name, [])

    def add_edge(self, edge):
        """Add an undirected edge; both adjacency lists receive a copy of the connection."""
        for node in (edge.source, edge.dest):
            self._adjacency.setdefault(node, [])
        self._adjacency[edge.source].append(edge)
        self._adjacency[edge.dest].append(Edge(edge.dest, edge.source, edge.distance, edge.line))
        self._edge_count += 1

    def neighbors(self, number):
        """Return the list of outgoing edges (``edge.dest`` is the neighbour) of a station number."""
        return self._adjacency.get(number, [])

    def nodes(self):
        """Return the list of all station numbers in the graph."""
        return list(self._adjacency.keys())

    def has_node(self, number):
        """Return True if the station number exists in the graph."""
        return number in self._adjacency

    def has_edge(self, a, b):
        """Return True if at least one connection exists between stations a and b."""
        return any(edge.dest == b for edge in self.neighbors(a))

    def set_edge_distance(self, a, b, distance, line=None):
        """Update the distance of connection(s) between stations a and b.

        If ``line`` is given only connections of that line are updated.

        Returns:
            bool: True if at least one connection was found and updated.
        """
        found = False
        for node, other in ((a, b), (b, a)):
            for edge in self._adjacency.get(node, []):
                if edge.dest == other and (line is None or edge.line == line):
                    edge.distance = float(distance)
                    found = True
        return found

    def number_of(self, name):
        """Return the station number of a station name (raises KeyError if unknown)."""
        return self.station_to_number[name]

    def name_of(self, number):
        """Return the station name of a station number (raises KeyError if unknown)."""
        return self.number_to_station[number]


class Station:
    """A subway station.

    Attributes:
        number: Station number used by the graph.
        name: Official station name.
        lines: List of line names serving the station.
    """

    def __init__(self, number, name, lines=None):
        self.number = number
        self.name = name
        self.lines = list(lines or [])

    @property
    def is_transfer_station(self):
        """A station served by more than one line is a transfer (interchange) station."""
        return len(self.lines) > 1


class Line:
    """A subway line.

    Attributes:
        name: Line name, e.g. "Line 1".
        code: Short code of the line (defaults to the name).
        station_sequence: Station names of the line in order of appearance.
    """

    def __init__(self, name, code=None, station_sequence=None):
        self.name = name
        self.code = code or name
        self.station_sequence = list(station_sequence or [])

    def add_station(self, name):
        """Append a station name to the sequence if it is not already present."""
        if name not in self.station_sequence:
            self.station_sequence.append(name)


class SubwayNetwork:
    """The complete subway network: graph, stations and lines, plus data management operations.

    Attributes:
        name: Name of the network.
        data_source_file: Path of the dataset the network was loaded from.
        version: Dataset version string.
        graph: The ``Graph`` instance holding the connections.
        stations: dict mapping station number -> ``Station``.
        lines: dict mapping line name -> ``Line``.
    """

    def __init__(self, name="Beijing Subway", data_source_file="", version="1.0"):
        self.name = name
        self.data_source_file = data_source_file
        self.version = version
        self.graph = Graph()
        self.stations = {}
        self.lines = {}

    # ------------------------------------------------------------------ construction
    @classmethod
    def from_data(cls, data, data_source_file=""):
        """Build a network from the dataset dictionary.

        Args:
            data: dict with ``stations`` ([{name, lines}]) and ``connections``
                  ([{source, dest, distance, line}]) lists.
            data_source_file: Optional path recorded in the network.

        Raises:
            DataFormatError: If the dataset is malformed.
        """
        if not isinstance(data, dict):
            raise DataFormatError("dataset must be a JSON object")
        network = cls(
            name=str(data.get("name", "Beijing Subway")),
            data_source_file=data_source_file,
            version=str(data.get("version", "1.0")),
        )
        try:
            for entry in data.get("stations", []):
                network._ensure_station(str(entry["name"]), entry.get("lines", []))
            for conn in data.get("connections", []):
                network.add_connection(
                    str(conn["source"]), str(conn["dest"]), conn["distance"], str(conn["line"])
                )
        except (KeyError, TypeError, ValueError) as exc:
            raise DataFormatError(f"malformed subway data: {exc}") from exc
        return network

    def _ensure_station(self, name, lines=()):
        """Return the number of a station, creating it (with the caller-assigned number) if needed."""
        name = name.strip()
        if not name:
            raise ValueError("station name must not be empty")
        number = self.graph.station_to_number.get(name)
        if number is None:
            number = len(self.stations)  # numbers are consecutive and never reused
            self.stations[number] = Station(number, name)
            self.graph.register_station(name, number)
        for line_name in lines:
            self._attach_line(number, str(line_name))
        return number

    def _attach_line(self, number, line_name):
        """Record that a station is served by a line and make sure the line exists."""
        station = self.stations[number]
        if line_name not in station.lines:
            station.lines.append(line_name)
        self.graph.set_station_lines(station.name, station.lines)
        if line_name not in self.lines:
            self.lines[line_name] = Line(line_name)

    def add_connection(self, source, dest, distance, line):
        """Add a connection between two stations on a line.

        Args:
            source: Name of the origin station.
            dest: Name of the destination station.
            distance: Distance in meters (non-negative number).
            line: Line name.

        Raises:
            ValueError: If the input is invalid.
        """
        source = source.strip()
        dest = dest.strip()
        if source == dest:
            raise ValueError("connection endpoints must be different stations")
        if isinstance(distance, bool) or not isinstance(distance, (int, float)) or distance < 0:
            raise ValueError(f"invalid distance for {source} - {dest}: {distance!r}")
        if not line:
            raise ValueError("connection must specify a line")
        a = self._ensure_station(source)
        b = self._ensure_station(dest)
        self.graph.add_edge(Edge(a, b, distance, line))
        self._attach_line(a, line)
        self._attach_line(b, line)
        line_obj = self.lines[line]
        line_obj.add_station(source)
        line_obj.add_station(dest)

    # ------------------------------------------------------------------ queries
    def has_station(self, name):
        """Return True if a station with exactly this name exists."""
        return name in self.graph.station_to_number

    def standardize_station_name(self, text):
        """Map user input to the official station name, or None if no station matches."""
        key = normalize_name(text)
        if not key:
            return None
        for name in self.graph.station_to_number:
            if normalize_name(name) == key:
                return name
        return None

    def standardize_line_name(self, text):
        """Map user input to the official line name, or None if no line matches."""
        key = normalize_name(text)
        if not key:
            return None
        for name in self.lines:
            if normalize_name(name) == key:
                return name
        return None

    def number_of(self, name):
        """Return the station number of a station name."""
        return self.graph.number_of(name)

    def name_of(self, number):
        """Return the station name of a station number."""
        return self.stations[number].name

    def lines_of(self, name):
        """Return a copy of the list of lines serving a station."""
        return list(self.stations[self.number_of(name)].lines)

    def station_names(self):
        """Return the sorted list of all station names."""
        return sorted(station.name for station in self.stations.values())

    # ------------------------------------------------------------------ updates
    def add_line(self, name, station_sequence, distances, code=None):
        """Add a new line with its ordered stations and the distances between consecutive stations.

        Args:
            name: New line name (must not exist yet).
            station_sequence: Ordered list of station names (at least two).
            distances: Distances in meters between consecutive stations (len = stations - 1).
            code: Optional short code for the line.

        Raises:
            ValueError: If the line already exists or the input is invalid.
        """
        name = name.strip()
        if not name:
            raise ValueError("line name must not be empty")
        if self.standardize_line_name(name) is not None:
            raise ValueError(f"line '{name}' already exists")
        seq = [s.strip() for s in station_sequence]
        if len(seq) < 2:
            raise ValueError("a line needs at least two stations")
        if len(distances) != len(seq) - 1:
            raise ValueError("number of distances must be one less than the number of stations")
        for distance in distances:  # validate everything before modifying the network
            if isinstance(distance, bool) or not isinstance(distance, (int, float)) or distance < 0:
                raise ValueError(f"invalid distance: {distance!r}")
        for i, distance in enumerate(distances):
            self.add_connection(seq[i], seq[i + 1], distance, name)
        self.lines[name].code = code or name

    def update_station(self, old_name, new_name=None, lines=None):
        """Rename a station and/or replace its list of lines.

        Raises:
            ValueError: If the station is unknown, the new name is taken, or a line is unknown.
        """
        if not self.has_station(old_name):
            raise ValueError(f"station '{old_name}' does not exist")
        number = self.number_of(old_name)
        station = self.stations[number]
        current = old_name
        if new_name is not None:
            new_name = new_name.strip()
            if new_name and new_name != old_name:
                if self.has_station(new_name):
                    raise ValueError(f"station '{new_name}' already exists")
                self.graph.rename_station(old_name, new_name)
                station.name = new_name
                for line in self.lines.values():
                    line.station_sequence = [new_name if s == old_name else s for s in line.station_sequence]
                current = new_name
        if lines is not None:
            for line_name in lines:
                if line_name not in self.lines:
                    raise ValueError(f"line '{line_name}' does not exist")
            station.lines = list(lines)
        self.graph.set_station_lines(current, station.lines)

    def update_distance(self, a, b, distance, line=None):
        """Update the distance (meters) between two adjacent stations.

        Returns:
            bool: True if a connection was found and updated.

        Raises:
            ValueError: If a station is unknown or the distance is invalid.
        """
        if not self.has_station(a) or not self.has_station(b):
            raise ValueError("both stations must exist to update a distance")
        if isinstance(distance, bool) or not isinstance(distance, (int, float)) or distance <= 0:
            raise ValueError(f"distance must be a positive number, got {distance!r}")
        return self.graph.set_edge_distance(self.number_of(a), self.number_of(b), distance, line)
