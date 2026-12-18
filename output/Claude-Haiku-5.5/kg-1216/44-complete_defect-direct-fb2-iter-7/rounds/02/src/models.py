"""Graph data structures and the Beijing Subway network model.

Station numbers are assigned by SubwayNetwork (the caller of Graph), not by
Graph itself. Each station name maps to exactly one station number, so a
station shared by several lines is a single vertex; line changes happen at
such vertices and are detected by comparing the lines of consecutive edges.
"""

from data_loader import load_subway_data


class SubwayDataError(Exception):
    """Raised when subway network data is inconsistent or unusable."""


class StationNotFoundError(SubwayDataError):
    """Raised when a station name or number is not part of the network."""


def normalize_station_name(name):
    """Return a comparison key for a station name.

    Whitespace is removed, letters are lower-cased, and a trailing '站'
    (or the English word 'station') is dropped, so 'Xizhimen Station' and
    'Xizhimen' or '西直门站' and '西直门' produce matching keys.
    """
    text = "".join(str(name).split()).lower()
    for suffix in ("station", "站"):
        if text.endswith(suffix) and len(text) > len(suffix):
            text = text[: -len(suffix)]
            break
    return text


class Edge:
    """An undirected weighted edge between two station numbers.

    Attributes:
        source: station number of one endpoint.
        dest: station number of the other endpoint.
        distance: physical distance in meters (also exposed as ``weight``).
        line: name of the subway line the segment belongs to.
    """

    __slots__ = ("source", "dest", "distance", "line")

    def __init__(self, source, dest, distance, line):
        self.source = source
        self.dest = dest
        self.distance = distance
        self.line = line

    @property
    def weight(self):
        """Edge weight used by shortest-path search (equals the distance in meters)."""
        return self.distance

    def other(self, vertex):
        """Return the endpoint opposite to ``vertex``.

        Raises:
            ValueError: if ``vertex`` is not an endpoint of this edge.
        """
        if vertex == self.source:
            return self.dest
        if vertex == self.dest:
            return self.source
        raise ValueError(f"vertex {vertex} is not an endpoint of this edge")

    def __repr__(self):
        return f"Edge({self.source}, {self.dest}, {self.distance}, {self.line!r})"


class Graph:
    """A weighted undirected graph stored as adjacency lists.

    Attributes:
        station_lines: dict mapping station name -> list of line names.
    """

    def __init__(self):
        self._adj = {}
        self.station_lines = {}

    def add_vertex(self, vertex):
        """Add a vertex if it is not already present."""
        if vertex not in self._adj:
            self._adj[vertex] = []

    def add_edge(self, edge):
        """Add an undirected edge, creating its endpoints if needed.

        Raises:
            TypeError: if ``edge`` is not an Edge.
            ValueError: if the edge weight is negative.
        """
        if not isinstance(edge, Edge):
            raise TypeError("add_edge expects an Edge instance")
        if edge.weight < 0:
            raise ValueError("edge weight must be non-negative")
        self.add_vertex(edge.source)
        self.add_vertex(edge.dest)
        self._adj[edge.source].append(edge)
        if edge.dest != edge.source:
            self._adj[edge.dest].append(edge)

    def adj(self, vertex):
        """Return the list of edges incident to ``vertex``."""
        return self._adj.get(vertex, [])

    def has_vertex(self, vertex):
        """Return True if ``vertex`` exists in the graph."""
        return vertex in self._adj

    def vertices(self):
        """Return a list of all vertices."""
        return list(self._adj)

    def edges(self):
        """Return a list of all distinct edges (each undirected edge once)."""
        seen = set()
        result = []
        for edge_list in self._adj.values():
            for edge in edge_list:
                if id(edge) not in seen:
                    seen.add(id(edge))
                    result.append(edge)
        return result

    def num_vertices(self):
        """Return the number of vertices."""
        return len(self._adj)

    def num_edges(self):
        """Return the number of distinct edges."""
        return len(self.edges())

    def set_station_lines(self, station_name, lines):
        """Record the lines serving a station (replaces any previous value)."""
        self.station_lines[station_name] = list(lines)

    def get_station_lines(self, station_name):
        """Return a copy of the lines serving a station."""
        return list(self.station_lines.get(station_name, []))


class SubwayNetwork:
    """Subway network model built from the dataset, with data management helpers.

    Attributes:
        graph: the weighted Graph over station numbers.
        station_to_number: dict station name -> station number.
        number_to_name: dict station number -> station name.
        line_stations: dict line name -> list of station names on that line.
    """

    def __init__(self, data=None):
        """Build the network.

        Args:
            data: dataset dict; if None the default dataset file is loaded.
        """
        if data is None:
            data = load_subway_data()
        self.graph = Graph()
        self.station_to_number = {}
        self.number_to_name = {}
        self.line_stations = {}
        self._next_number = 0
        self._load(data)

    # ----- construction ---------------------------------------------------

    def _load(self, data):
        """Populate the network from the dataset dictionary."""
        for station in data.get("stations", []):
            self.add_station(station["name"], station.get("lines", []))
        for conn in data.get("connections", []):
            self.add_connection(conn["source"], conn["dest"], conn["distance"], conn["line"])

    def _add_line_membership(self, name, line):
        """Ensure a station is recorded as serving a line."""
        lines = self.graph.station_lines.get(name, [])
        if line not in lines:
            self.graph.set_station_lines(name, lines + [line])
        members = self.line_stations.setdefault(line, [])
        if name not in members:
            members.append(name)

    def add_station(self, name, lines=()):
        """Add a station (or merge lines into an existing station).

        Args:
            name: official station name.
            lines: iterable of line names serving the station.

        Returns:
            The station number assigned to the station.
        """
        if not isinstance(name, str) or not name.strip():
            raise ValueError("station name must be a non-empty string")
        if name not in self.station_to_number:
            number = self._next_number
            self._next_number += 1
            self.station_to_number[name] = number
            self.number_to_name[number] = name
            self.graph.add_vertex(number)
            self.graph.set_station_lines(name, [])
        for line in lines:
            self._add_line_membership(name, line)
        return self.station_to_number[name]

    def add_connection(self, source, dest, distance, line):
        """Add a direct track segment between two existing stations.

        Raises:
            StationNotFoundError: if either station is unknown.
            ValueError: if the distance is not positive or endpoints coincide.
        """
        source_num = self.get_station_number(source)
        dest_num = self.get_station_number(dest)
        if source_num == dest_num:
            raise ValueError("a connection must join two different stations")
        if not isinstance(distance, (int, float)) or distance <= 0:
            raise ValueError("connection distance must be a positive number of meters")
        self._add_line_membership(source, line)
        self._add_line_membership(dest, line)
        self.graph.add_edge(Edge(source_num, dest_num, distance, line))

    # ----- queries --------------------------------------------------------

    def find_station(self, name):
        """Return the canonical official name matching ``name``, or None.

        Exact matches win; otherwise a normalized comparison is used
        (ignoring whitespace, case and a trailing '站'/'station').
        """
        if name in self.station_to_number:
            return name
        key = normalize_station_name(name)
        if not key:
            return None
        matches = [n for n in self.station_to_number if normalize_station_name(n) == key]
        return matches[0] if len(matches) == 1 else None

    def get_station_number(self, name):
        """Return the station number for an official station name.

        Raises:
            StationNotFoundError: if the station is unknown.
        """
        if name not in self.station_to_number:
            raise StationNotFoundError(f"station '{name}' does not exist")
        return self.station_to_number[name]

    def get_station_name(self, number):
        """Return the station name for a station number."""
        if number not in self.number_to_name:
            raise StationNotFoundError(f"no station with number {number}")
        return self.number_to_name[number]

    def station_names(self):
        """Return all station names in numbering order."""
        return [self.number_to_name[n] for n in sorted(self.number_to_name)]

    def line_names(self):
        """Return all line names, sorted alphabetically."""
        return sorted(self.line_stations)

    def stations_on_line(self, line):
        """Return a copy of the station names served by a line."""
        return list(self.line_stations.get(line, []))

    # ----- data update mechanisms ----------------------------------------

    def add_line(self, line, stations, distances):
        """Add a new line from an ordered station list and consecutive distances.

        Args:
            line: new line name (must not already exist).
            stations: ordered list of station names (new or existing).
            distances: distances in meters between consecutive stations
                (length must be len(stations) - 1).

        Raises:
            ValueError: on invalid input or duplicate line name.
        """
        if not line or not isinstance(line, str):
            raise ValueError("line name must be a non-empty string")
        if line in self.line_stations:
            raise ValueError(f"line '{line}' already exists")
        if len(stations) < 2:
            raise ValueError("a line needs at least two stations")
        if len(distances) != len(stations) - 1:
            raise ValueError("expected one distance per pair of consecutive stations")
        for dist in distances:
            if not isinstance(dist, (int, float)) or dist <= 0:
                raise ValueError("all distances must be positive numbers of meters")
        for name in stations:
            self.add_station(name, [line])
        for i, dist in enumerate(distances):
            self.add_connection(stations[i], stations[i + 1], dist, line)

    def modify_station(self, old_name, new_name=None, lines=None):
        """Rename a station and/or replace the lines serving it.

        Returns:
            The (possibly new) official name of the station.

        Raises:
            StationNotFoundError: if ``old_name`` is unknown.
            ValueError: if ``new_name`` already belongs to another station.
        """
        number = self.get_station_number(old_name)
        name = old_name
        if new_name and new_name != old_name:
            if new_name in self.station_to_number:
                raise ValueError(f"station '{new_name}' already exists")
            self.station_to_number.pop(old_name)
            self.station_to_number[new_name] = number
            self.number_to_name[number] = new_name
            self.graph.station_lines[new_name] = self.graph.station_lines.pop(old_name, [])
            for members in self.line_stations.values():
                for i, member in enumerate(members):
                    if member == old_name:
                        members[i] = new_name
            name = new_name
        if lines is not None:
            new_lines = list(lines)
            old_lines = self.graph.get_station_lines(name)
            for line in old_lines:
                if line not in new_lines and name in self.line_stations.get(line, []):
                    self.line_stations[line].remove(name)
            self.graph.set_station_lines(name, [])
            for line in new_lines:
                self._add_line_membership(name, line)
        return name

    def update_distance(self, source, dest, distance, line=None):
        """Update the distance of the segment(s) between two adjacent stations.

        Args:
            source, dest: official station names.
            distance: new distance in meters (positive).
            line: optionally restrict the update to segments of this line.

        Returns:
            Number of segments updated.

        Raises:
            StationNotFoundError: if a station is unknown.
            SubwayDataError: if no matching segment exists.
            ValueError: if the distance is not positive.
        """
        if not isinstance(distance, (int, float)) or distance <= 0:
            raise ValueError("distance must be a positive number of meters")
        source_num = self.get_station_number(source)
        dest_num = self.get_station_number(dest)
        count = 0
        for edge in self.graph.adj(source_num):
            if edge.other(source_num) == dest_num and (line is None or edge.line == line):
                edge.distance = distance
                count += 1
        if count == 0:
            raise SubwayDataError(f"no connection between '{source}' and '{dest}'")
        return count
