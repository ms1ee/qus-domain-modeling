"""
Graph and network models for the Beijing Subway.

- Edge:          a weighted, undirected connection between two station numbers.
- Graph:         a weighted undirected graph with adjacency lists.
- SubwayNetwork: maps station names to numbers, owns the graph and provides
                 data management operations (add/modify stations, lines and
                 distances, and serialisation back to the JSON structure).

Station numbers are assigned by ``SubwayNetwork``; ``Graph`` only stores them.
"""

from data_loader import SubwayDataError


class UnknownStationError(ValueError):
    """Raised when a station name or number is not present in the network."""


def _unique(items):
    """Return the items with duplicates removed while preserving order."""
    return list(dict.fromkeys(str(item).strip() for item in items if str(item).strip()))


def _normalize_key(text):
    """
    Build a comparison key for station names: whitespace and case are ignored
    and a trailing Chinese "station" character (站) is dropped.
    """
    key = "".join(str(text).split()).casefold()
    if key.endswith("站") and len(key) > 1:
        key = key[:-1]
    return key


class Edge:
    """
    A weighted undirected edge between two station numbers.

    Attributes:
        source: Station number of one endpoint.
        dest: Station number of the other endpoint.
        line: Name of the subway line this segment belongs to.
        distance: Physical distance in meters (int).
        weight: Edge weight used by shortest path algorithms (equal to distance).
    """

    __slots__ = ("source", "dest", "line", "_distance")

    def __init__(self, source, dest, distance, line):
        self.source = source
        self.dest = dest
        self.line = line
        self._distance = 0
        self.distance = distance

    @property
    def distance(self):
        """Distance between the two stations in meters."""
        return self._distance

    @distance.setter
    def distance(self, value):
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ValueError(f"distance must be a number of meters, got {value!r}")
        if isinstance(value, float):
            if not value.is_integer():
                raise ValueError(f"distance must be a whole number of meters, got {value!r}")
            value = int(value)
        if value < 0:
            raise ValueError(f"distance cannot be negative, got {value}")
        self._distance = value

    @property
    def weight(self):
        """Edge weight for shortest path computation (the distance in meters)."""
        return self._distance

    def other(self, vertex):
        """Return the endpoint opposite to ``vertex``."""
        if vertex == self.source:
            return self.dest
        if vertex == self.dest:
            return self.source
        raise ValueError(f"vertex {vertex} is not an endpoint of this edge")

    def __repr__(self):
        return f"Edge({self.source}, {self.dest}, {self._distance}, {self.line!r})"


class Graph:
    """
    Weighted undirected graph stored as adjacency lists.

    Attributes:
        station_lines: dict mapping station name to the list of line names
            serving that station. Used to detect transfer stations.
    """

    def __init__(self):
        self._adj = {}
        self._edges = []
        self.station_lines = {}

    # ----- vertices -------------------------------------------------------
    def add_vertex(self, v):
        """Add a vertex (station number) if it does not already exist."""
        if v not in self._adj:
            self._adj[v] = []

    def has_vertex(self, v):
        """Return True if the vertex exists in the graph."""
        return v in self._adj

    def vertices(self):
        """Return a list of all vertices."""
        return list(self._adj.keys())

    @property
    def num_vertices(self):
        """Number of vertices in the graph."""
        return len(self._adj)

    # ----- edges ----------------------------------------------------------
    def add_edge(self, edge):
        """Add an undirected edge, creating missing endpoint vertices."""
        self.add_vertex(edge.source)
        self.add_vertex(edge.dest)
        self._adj[edge.source].append(edge)
        if edge.dest != edge.source:
            self._adj[edge.dest].append(edge)
        self._edges.append(edge)

    def adj(self, v):
        """Return the list of edges incident to vertex ``v``."""
        return self._adj.get(v, [])

    def edges(self):
        """Return a list of all edges (each undirected edge appears once)."""
        return list(self._edges)

    @property
    def num_edges(self):
        """Number of edges in the graph."""
        return len(self._edges)

    def edges_between(self, u, v):
        """Return all edges that connect vertices ``u`` and ``v``."""
        return [e for e in self._adj.get(u, []) if e.other(u) == v]

    def remove_edge(self, edge):
        """Remove an edge (matched by identity) from the graph."""
        self._edges = [e for e in self._edges if e is not edge]
        for v in {edge.source, edge.dest}:
            if v in self._adj:
                self._adj[v] = [e for e in self._adj[v] if e is not edge]

    # ----- station line information --------------------------------------
    def set_station_lines(self, station_name, lines):
        """Set the list of lines that serve a station."""
        self.station_lines[station_name] = list(lines)

    def get_station_lines(self, station_name):
        """Return a copy of the line list for a station (empty if unknown)."""
        return list(self.station_lines.get(station_name, []))


class SubwayNetwork:
    """
    The Beijing Subway network: station registry plus weighted graph.

    Attributes:
        graph: The underlying Graph instance.
        station_to_number: dict mapping official station name to station number.
        number_to_station: dict mapping station number to station name.
    """

    def __init__(self):
        self.graph = Graph()
        self.station_to_number = {}
        self.number_to_station = {}
        self._next_number = 0

    # ----- construction ---------------------------------------------------
    @classmethod
    def from_data(cls, data):
        """
        Build a network from the parsed JSON structure.

        Args:
            data: dict with ``stations`` and ``connections`` lists.

        Returns:
            SubwayNetwork: the populated network.

        Raises:
            SubwayDataError: if the data is structurally invalid.
        """
        if not isinstance(data, dict):
            raise SubwayDataError("subway data must be a dictionary")
        network = cls()
        for station in data.get("stations", []):
            try:
                name = station["name"]
                lines = station.get("lines", [])
                network.add_station(name, lines)
            except (KeyError, TypeError, AttributeError) as exc:
                raise SubwayDataError(f"invalid station record {station!r}: {exc}") from exc
            except ValueError as exc:
                raise SubwayDataError(str(exc)) from exc
        for conn in data.get("connections", []):
            try:
                network.add_connection(
                    conn["source"], conn["dest"], conn["distance"], conn["line"],
                    sync_lines=False,
                )
            except (KeyError, TypeError, AttributeError) as exc:
                raise SubwayDataError(f"invalid connection record {conn!r}: {exc}") from exc
            except ValueError as exc:
                raise SubwayDataError(f"invalid connection record {conn!r}: {exc}") from exc
        return network

    # ----- lookups --------------------------------------------------------
    def has_station(self, name):
        """Return True if a station with this exact name exists."""
        return name in self.station_to_number

    def get_number(self, name):
        """Return the station number for an exact station name."""
        if name not in self.station_to_number:
            raise UnknownStationError(f"Station '{name}' does not exist")
        return self.station_to_number[name]

    def get_name(self, number):
        """Return the station name for a station number."""
        if number not in self.number_to_station:
            raise UnknownStationError(f"Station number {number} does not exist")
        return self.number_to_station[number]

    def station_names(self):
        """Return all station names sorted alphabetically."""
        return sorted(self.station_to_number)

    def lines_of(self, name):
        """Return the lines serving the station."""
        self.get_number(name)
        return self.graph.get_station_lines(name)

    def is_transfer_station(self, name):
        """Return True if more than one line serves the station."""
        return len(self.lines_of(name)) > 1

    def all_lines(self):
        """Return the sorted set of all line names in the network."""
        lines = set()
        for station_lines in self.graph.station_lines.values():
            lines.update(station_lines)
        for edge in self.graph.edges():
            lines.add(edge.line)
        return sorted(lines)

    def stations_on_line(self, line):
        """Return the names of stations served by ``line`` in registration order."""
        return [name for name in self.station_to_number
                if line in self.graph.station_lines.get(name, [])]

    def resolve_name(self, user_input):
        """
        Standardise a user-supplied station name.

        Matching ignores surrounding whitespace, inner spaces, letter case and
        a trailing "站". Returns the official station name or None.
        """
        if user_input is None:
            return None
        text = str(user_input).strip()
        if not text:
            return None
        if text in self.station_to_number:
            return text
        key = _normalize_key(text)
        for name in self.station_to_number:
            if _normalize_key(name) == key:
                return name
        return None

    # ----- data management ------------------------------------------------
    def add_station(self, name, lines=()):
        """
        Register a new station.

        Returns:
            int: the newly assigned station number.
        """
        name = str(name).strip()
        if not name:
            raise ValueError("station name cannot be empty")
        if name in self.station_to_number:
            raise ValueError(f"station '{name}' already exists")
        number = self._next_number
        self._next_number += 1
        self.station_to_number[name] = number
        self.number_to_station[number] = name
        self.graph.add_vertex(number)
        self.graph.set_station_lines(name, _unique(lines))
        return number

    def set_station_lines(self, name, lines):
        """Replace the line list of an existing station."""
        self.get_number(name)
        self.graph.set_station_lines(name, _unique(lines))

    def rename_station(self, old_name, new_name):
        """Rename an existing station; graph connections are preserved."""
        number = self.get_number(old_name)
        new_name = str(new_name).strip()
        if not new_name:
            raise ValueError("new station name cannot be empty")
        if new_name in self.station_to_number and new_name != old_name:
            raise ValueError(f"station '{new_name}' already exists")
        del self.station_to_number[old_name]
        self.station_to_number[new_name] = number
        self.number_to_station[number] = new_name
        lines = self.graph.station_lines.pop(old_name, [])
        self.graph.station_lines[new_name] = lines

    def add_connection(self, source, dest, distance, line, sync_lines=True):
        """
        Add a direct connection between two existing stations.

        Args:
            source: Canonical name of the first station.
            dest: Canonical name of the second station.
            distance: Distance in meters.
            line: Line name of the connection.
            sync_lines: If True, add ``line`` to both stations' line lists when missing.

        Returns:
            Edge: the created edge.
        """
        u = self.get_number(source)
        v = self.get_number(dest)
        if u == v:
            raise ValueError("source and destination stations must differ")
        if not line:
            raise ValueError("connection line cannot be empty")
        edge = Edge(u, v, distance, line)
        self.graph.add_edge(edge)
        if sync_lines:
            for number in (u, v):
                name = self.number_to_station[number]
                station_lines = self.graph.station_lines.setdefault(name, [])
                if line not in station_lines:
                    station_lines.append(line)
        return edge

    def update_distance(self, source, dest, distance, line=None):
        """
        Update the distance of the connection(s) between two stations.

        Args:
            source: Canonical station name.
            dest: Canonical station name.
            distance: New distance in meters.
            line: Optionally restrict the update to connections of this line.

        Returns:
            int: number of connections updated.

        Raises:
            ValueError: if no matching connection exists.
        """
        u = self.get_number(source)
        v = self.get_number(dest)
        edges = [e for e in self.graph.edges_between(u, v) if line is None or e.line == line]
        if not edges:
            raise ValueError(f"no connection between '{source}' and '{dest}'")
        for edge in edges:
            edge.distance = distance
        return len(edges)

    def add_line(self, line, station_names, distances):
        """
        Add a new line made of consecutive existing stations.

        Args:
            line: New line name (must not exist yet).
            station_names: Ordered canonical station names along the line.
            distances: Distances in meters between consecutive stations
                (length must be ``len(station_names) - 1``).

        Returns:
            list[Edge]: the created connections.
        """
        line = str(line).strip()
        if not line:
            raise ValueError("line name cannot be empty")
        if line in self.all_lines():
            raise ValueError(f"line '{line}' already exists")
        names = list(station_names)
        distances = list(distances)
        if len(names) < 2:
            raise ValueError("a line needs at least two stations")
        if len(distances) != len(names) - 1:
            raise ValueError("number of distances must be one less than number of stations")
        for name in names:
            self.get_number(name)
        return [self.add_connection(names[i], names[i + 1], distances[i], line)
                for i in range(len(distances))]

    def to_data(self):
        """Serialise the network back to the JSON structure."""
        stations = [
            {"name": name, "lines": self.graph.get_station_lines(name)}
            for name in self.station_to_number
        ]
        connections = [
            {
                "source": self.number_to_station[e.source],
                "dest": self.number_to_station[e.dest],
                "distance": e.distance,
                "line": e.line,
            }
            for e in self.graph.edges()
        ]
        return {"stations": stations, "connections": connections}
