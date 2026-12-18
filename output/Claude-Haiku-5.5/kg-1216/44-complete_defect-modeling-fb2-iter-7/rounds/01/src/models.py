"""Domain models for the Beijing Subway network.

Contains the weighted undirected ``Graph`` used by the path-finding module,
lightweight ``Station`` and ``Line`` records, and the ``SubwayNetwork`` class
which owns the dataset, assigns station numbers, and supports data updates.
"""

from dataclasses import dataclass, field


def _normalise_key(text):
    """Return a comparison key for a station or line name.

    Whitespace is collapsed and the text is case-folded so that user input such
    as ``"  xizhimen "`` matches the official name ``"Xizhimen"``.
    """
    return " ".join(str(text).split()).casefold()


class Edge:
    """A weighted, line-labelled connection between two station numbers.

    Attributes:
        source: Station number of the origin.
        dest: Station number of the destination.
        distance: Distance in meters (the edge weight).
        line: Name of the subway line operating this connection.
    """

    __slots__ = ("source", "dest", "distance", "line")

    def __init__(self, source, dest, distance, line):
        self.source = source
        self.dest = dest
        self.distance = distance
        self.line = line

    @property
    def weight(self):
        """Edge weight used by shortest-path search (equal to the distance)."""
        return self.distance

    def reversed(self):
        """Return the same connection traversed in the opposite direction."""
        return Edge(self.dest, self.source, self.distance, self.line)

    def __repr__(self):
        return f"Edge({self.source!r}, {self.dest!r}, {self.distance!r}, {self.line!r})"


class Graph:
    """Weighted undirected graph stored as adjacency lists.

    Vertices are station numbers. Station numbers are assigned by the caller
    (see ``SubwayNetwork``); the graph itself never generates them.

    Attributes:
        station_lines: Mapping of station name to the list of line names that
            serve the station.
    """

    def __init__(self):
        self._adjacency = {}
        self._edge_count = 0
        self.station_lines = {}

    def add_vertex(self, vertex):
        """Add a vertex if it does not already exist."""
        self._adjacency.setdefault(vertex, [])

    def has_vertex(self, vertex):
        """Return True if the vertex exists in the graph."""
        return vertex in self._adjacency

    def vertices(self):
        """Return a list of all vertex numbers."""
        return list(self._adjacency.keys())

    def set_station_lines(self, station_name, lines):
        """Record the lines serving a station, removing duplicates and keeping order."""
        self.station_lines[station_name] = list(dict.fromkeys(lines))

    def add_edge(self, edge):
        """Add an undirected edge (stored in both adjacency lists)."""
        self.add_vertex(edge.source)
        self.add_vertex(edge.dest)
        self._adjacency[edge.source].append(edge)
        self._adjacency[edge.dest].append(edge.reversed())
        self._edge_count += 1

    def adj(self, vertex):
        """Return the outgoing edges of a vertex.

        The returned list must be treated as read-only.
        """
        return self._adjacency.get(vertex, [])

    @property
    def num_vertices(self):
        """Number of vertices in the graph."""
        return len(self._adjacency)

    @property
    def num_edges(self):
        """Number of undirected edges in the graph."""
        return self._edge_count


@dataclass
class Station:
    """A subway station with its number and the lines that serve it."""

    name: str
    number: int
    lines: list = field(default_factory=list)

    @property
    def is_transfer_station(self):
        """True if more than one line serves the station."""
        return len(self.lines) > 1


@dataclass
class Line:
    """A subway line and its ordered station names."""

    name: str
    line_id: str = ""
    color: str = ""
    station_names: list = field(default_factory=list)

    def __post_init__(self):
        if not self.line_id:
            self.line_id = self.name.lower().replace(" ", "_")


def _validate_distance(distance):
    """Ensure a distance is a positive number of meters."""
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise ValueError(f"Distance must be a number, got {distance!r}")
    if distance <= 0:
        raise ValueError(f"Distance must be positive, got {distance!r}")


def _to_connection(raw):
    """Convert one raw connection record from the dataset into a normalised dict."""
    try:
        source = str(raw["source"])
        dest = str(raw["dest"])
        distance = raw["distance"]
        line = str(raw["line"])
    except (KeyError, TypeError) as exc:
        raise ValueError(f"Malformed connection record: {raw!r}") from exc
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise ValueError(f"Connection distance must be a number: {raw!r}")
    return {"source": source, "dest": dest, "distance": distance, "line": line}


class SubwayNetwork:
    """The Beijing Subway network: stations, connections, lines and the graph.

    The connection list is the source of truth. Whenever the data changes, the
    station numbering and the ``Graph`` are rebuilt from it.

    Attributes:
        data_source: Human readable name of the data source.
        station_to_number: Mapping of station name to station number.
        number_to_name: Mapping of station number to station name.
        graph: The weighted ``Graph`` of the network.
    """

    def __init__(self, data_source="unknown"):
        self.data_source = data_source
        self.station_to_number = {}
        self.number_to_name = {}
        self.graph = Graph()
        self._station_lines = {}   # station name -> ordered list of line names
        self._connections = []     # list of normalised connection dicts
        self._lines = {}           # line name -> ordered list of station names
        self._name_index = {}      # normalised key -> official station name

    # ------------------------------------------------------------------ #
    # Construction
    # ------------------------------------------------------------------ #
    @classmethod
    def from_data(cls, data, data_source="subway_data.json"):
        """Build a network from the dataset dictionary.

        Args:
            data: Dictionary with ``stations`` and ``connections`` lists.
            data_source: Name recorded as the data source.

        Returns:
            SubwayNetwork: The constructed network.

        Raises:
            ValueError: If a record is malformed.
        """
        network = cls(data_source)
        for entry in data.get("stations", []):
            try:
                name = str(entry["name"])
                lines = [str(line) for line in entry.get("lines", [])]
            except (KeyError, TypeError, AttributeError) as exc:
                raise ValueError(f"Malformed station record: {entry!r}") from exc
            network._station_lines[name] = list(dict.fromkeys(lines))
        for raw in data.get("connections", []):
            network._connections.append(_to_connection(raw))
        network._rebuild()
        return network

    def _rebuild(self):
        """Recompute station numbers, the graph and the line index from connections."""
        # Endpoints that are not listed in the station data are added with the
        # line of the connection that references them.
        for conn in self._connections:
            self._station_lines.setdefault(conn["source"], [conn["line"]])
            self._station_lines.setdefault(conn["dest"], [conn["line"]])

        self.station_to_number = {}
        self.number_to_name = {}
        self._name_index = {}
        self.graph = Graph()

        for number, name in enumerate(self._station_lines):
            self.station_to_number[name] = number
            self.number_to_name[number] = name
            self._name_index.setdefault(_normalise_key(name), name)
            self.graph.add_vertex(number)
            self.graph.set_station_lines(name, self._station_lines[name])

        for conn in self._connections:
            self.graph.add_edge(
                Edge(
                    self.station_to_number[conn["source"]],
                    self.station_to_number[conn["dest"]],
                    conn["distance"],
                    conn["line"],
                )
            )

        self._lines = {}
        for conn in self._connections:
            stations = self._lines.setdefault(conn["line"], [])
            for name in (conn["source"], conn["dest"]):
                if name not in stations:
                    stations.append(name)

    # ------------------------------------------------------------------ #
    # Queries
    # ------------------------------------------------------------------ #
    @property
    def station_count(self):
        """Number of stations in the network."""
        return len(self._station_lines)

    @property
    def connection_count(self):
        """Number of connections (edges) in the network."""
        return len(self._connections)

    def station_names(self):
        """Return all station names in numbering order."""
        return list(self._station_lines.keys())

    def has_station(self, name):
        """Return True if the exact station name exists."""
        return name in self._station_lines

    def standardize_name(self, raw):
        """Map user input to the official station name.

        Returns:
            str or None: The official name, or None if no station matches.
        """
        if raw is None:
            return None
        return self._name_index.get(_normalise_key(raw))

    def number_of(self, name):
        """Return the station number of an official station name."""
        if name not in self.station_to_number:
            raise KeyError(f"Unknown station: {name!r}")
        return self.station_to_number[name]

    def name_of(self, number):
        """Return the official station name for a station number."""
        if number not in self.number_to_name:
            raise KeyError(f"Unknown station number: {number!r}")
        return self.number_to_name[number]

    def lines_of(self, name):
        """Return a copy of the list of lines serving a station."""
        if name not in self._station_lines:
            raise KeyError(f"Unknown station: {name!r}")
        return list(self._station_lines[name])

    def is_transfer_station(self, name):
        """Return True if the station is served by more than one line."""
        return len(self.lines_of(name)) > 1

    def line_names(self):
        """Return the sorted list of all line names."""
        return sorted(self._lines.keys())

    def stations_on_line(self, line_name):
        """Return the station names of a line in order of appearance."""
        return list(self._lines.get(line_name, []))

    def connections(self):
        """Return a copy of all connection records."""
        return [dict(conn) for conn in self._connections]

    def get_station(self, name):
        """Return a ``Station`` record for an official station name."""
        return Station(name, self.number_of(name), self.lines_of(name))

    # ------------------------------------------------------------------ #
    # Data update mechanisms
    # ------------------------------------------------------------------ #
    def add_line(self, line_name, station_names, distances):
        """Add a new line described by its ordered stations and segment distances.

        Args:
            line_name: Name of the new line (must be unique).
            station_names: Ordered list of station names on the line. Names that
                match existing stations are reused; unknown names create stations.
            distances: Distances in meters between consecutive stations.

        Raises:
            ValueError: If the input is inconsistent.
        """
        line_name = str(line_name).strip()
        if not line_name:
            raise ValueError("Line name must not be empty")
        if line_name in self._lines:
            raise ValueError(f"Line '{line_name}' already exists")

        stations = []
        for raw in station_names:
            official = self.standardize_name(raw)
            stations.append(official if official is not None else str(raw).strip())
        if len(stations) < 2:
            raise ValueError("A line needs at least two stations")
        if len(distances) != len(stations) - 1:
            raise ValueError("Number of distances must be one less than the number of stations")
        for distance in distances:
            _validate_distance(distance)

        for i in range(len(stations) - 1):
            self._connections.append(
                {
                    "source": stations[i],
                    "dest": stations[i + 1],
                    "distance": distances[i],
                    "line": line_name,
                }
            )
        for name in stations:
            lines = self._station_lines.setdefault(name, [])
            if line_name not in lines:
                lines.append(line_name)
        self._rebuild()

    def modify_station(self, old_name, new_name=None, lines=None):
        """Rename a station and/or replace its list of lines.

        Args:
            old_name: Official name of the station to modify.
            new_name: New name for the station, or None to keep the name.
            lines: New list of lines, or None to keep the current lines.

        Raises:
            KeyError: If the station does not exist.
            ValueError: If the new name is empty or already used.
        """
        if old_name not in self._station_lines:
            raise KeyError(f"Unknown station: {old_name!r}")

        target = old_name
        if new_name is not None and str(new_name).strip() and new_name != old_name:
            target = str(new_name).strip()
            if target in self._station_lines:
                raise ValueError(f"Station '{target}' already exists")

        # Rebuild the station dictionary to keep numbering order stable.
        updated = {}
        for name, station_lines in self._station_lines.items():
            if name == old_name:
                updated[target] = list(station_lines) if lines is None else list(dict.fromkeys(lines))
            else:
                updated[name] = station_lines
        self._station_lines = updated

        if target != old_name:
            for conn in self._connections:
                if conn["source"] == old_name:
                    conn["source"] = target
                if conn["dest"] == old_name:
                    conn["dest"] = target
        self._rebuild()

    def update_distance(self, station_a, station_b, distance, line=None):
        """Update the distance between two directly connected stations.

        Args:
            station_a: Official name of one station.
            station_b: Official name of the other station.
            distance: New distance in meters.
            line: If given, only connections of this line are updated.

        Returns:
            int: Number of connection records updated.

        Raises:
            ValueError: If the distance is invalid or no matching connection exists.
        """
        _validate_distance(distance)
        pair = {station_a, station_b}
        count = 0
        for conn in self._connections:
            if {conn["source"], conn["dest"]} == pair and (line is None or conn["line"] == line):
                conn["distance"] = distance
                count += 1
        if count == 0:
            raise ValueError(
                f"No connection between '{station_a}' and '{station_b}'"
                + (f" on line '{line}'" if line else "")
            )
        self._rebuild()
        return count
