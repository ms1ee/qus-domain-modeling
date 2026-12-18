"""Graph data structures and the subway network model."""


class StationNotFoundError(Exception):
    """Raised when a station name cannot be resolved to a known station."""


class Edge:
    """A weighted, undirected edge between two station numbers.

    Attributes:
        source: Station number of one endpoint.
        dest: Station number of the other endpoint.
        weight: Distance in meters (used as the edge weight).
        line: Name of the subway line the connection belongs to.
    """

    def __init__(self, source, dest, distance, line):
        self.source = source
        self.dest = dest
        self.weight = distance
        self.line = line

    @property
    def distance(self):
        """Alias of weight (distance in meters)."""
        return self.weight

    def other(self, vertex):
        """Return the endpoint opposite to the given vertex."""
        if vertex == self.source:
            return self.dest
        if vertex == self.dest:
            return self.source
        raise ValueError(f"vertex {vertex} is not an endpoint of this edge")

    def __repr__(self):
        return f"Edge({self.source}, {self.dest}, {self.weight}, {self.line!r})"


class Graph:
    """Weighted undirected graph using adjacency lists.

    Station numbers are assigned by the caller. The graph also keeps a
    mapping from station names to the lines serving them.
    """

    def __init__(self):
        self._adj = {}           # station number -> list[Edge]
        self._edge_count = 0
        self.station_lines = {}  # station name -> list[str]

    def add_vertex(self, vertex):
        """Add a vertex if it is not present yet."""
        self._adj.setdefault(vertex, [])

    def add_edge(self, edge):
        """Add an undirected edge; it is stored in both endpoint adjacency lists."""
        if edge.source == edge.dest:
            raise ValueError("self-loops are not allowed in the subway graph")
        self.add_vertex(edge.source)
        self.add_vertex(edge.dest)
        self._adj[edge.source].append(edge)
        self._adj[edge.dest].append(edge)
        self._edge_count += 1

    def adj(self, vertex):
        """Return the list of edges incident to the vertex (do not modify)."""
        return self._adj.get(vertex, [])

    def vertices(self):
        """Return a list of all vertex (station number) values."""
        return list(self._adj.keys())

    def edges(self):
        """Return each undirected edge exactly once."""
        result = []
        for vertex, incident in self._adj.items():
            for edge in incident:
                if edge.source == vertex:
                    result.append(edge)
        return result

    def has_vertex(self, vertex):
        return vertex in self._adj

    def num_vertices(self):
        return len(self._adj)

    def num_edges(self):
        return self._edge_count

    def set_station_lines(self, station_name, lines):
        """Set the list of lines serving a station."""
        self.station_lines[station_name] = list(lines)

    def get_station_lines(self, station_name):
        """Return the lines serving a station (empty list if unknown)."""
        return list(self.station_lines.get(station_name, []))

    def update_edge_weight(self, u, v, weight, line=None):
        """Update the weight of edges between u and v.

        Args:
            u, v: Station numbers.
            weight: New distance in meters.
            line: If given, only edges on this line are updated.

        Returns:
            int: Number of edges updated.
        """
        count = 0
        for edge in self._adj.get(u, []):
            if {edge.source, edge.dest} == {u, v} and (line is None or edge.line == line):
                edge.weight = weight
                count += 1
        return count


class SubwayNetwork:
    """Subway network model: station numbering, graph and line information."""

    def __init__(self, data=None):
        self.graph = Graph()
        self.station_to_number = {}   # station name -> number
        self.number_to_station = []   # number -> station name
        if data is not None:
            self.load_data(data)

    # ----- construction and lookup -------------------------------------

    def load_data(self, data):
        """Populate the network from a dataset dict."""
        for station in data.get("stations", []):
            self.add_station(station["name"], station.get("lines", []))
        for conn in data.get("connections", []):
            self.add_connection(conn["source"], conn["dest"], conn["distance"], conn["line"])

    def add_station(self, name, lines=None):
        """Add a station (or extend an existing one with more lines).

        Returns:
            int: Station number.
        """
        if not isinstance(name, str) or not name.strip():
            raise ValueError("station name must be a non-empty string")
        if name not in self.station_to_number:
            number = len(self.number_to_station)
            self.number_to_station.append(name)
            self.station_to_number[name] = number
            self.graph.add_vertex(number)
            self.graph.set_station_lines(name, [])
        station_lines = self.graph.station_lines.setdefault(name, [])
        for line in lines or []:
            if line not in station_lines:
                station_lines.append(line)
        return self.station_to_number[name]

    def add_connection(self, source_name, dest_name, distance, line):
        """Add a direct connection between two stations on a line.

        Returns:
            Edge: The created edge.
        """
        if not isinstance(distance, (int, float)) or isinstance(distance, bool) or distance <= 0:
            raise ValueError(f"distance must be a positive number, got {distance!r}")
        u = self.add_station(source_name)
        v = self.add_station(dest_name)
        edge = Edge(u, v, distance, line)
        self.graph.add_edge(edge)
        return edge

    def resolve(self, name):
        """Return the station number for an exact station name.

        Raises:
            StationNotFoundError: If the station is unknown.
        """
        if name not in self.station_to_number:
            raise StationNotFoundError(f"station '{name}' does not exist")
        return self.station_to_number[name]

    def get_name(self, number):
        """Return the station name for a station number."""
        return self.number_to_station[number]

    def standardize_name(self, raw):
        """Map a user-entered name to the official station name.

        Matching ignores surrounding/extra whitespace and letter case.

        Returns:
            str or None: Official name, or None if no station matches.
        """
        if not isinstance(raw, str):
            return None
        cleaned = " ".join(raw.split())
        if not cleaned:
            return None
        if cleaned in self.station_to_number:
            return cleaned
        folded = cleaned.casefold()
        compact = folded.replace(" ", "")
        for name in self.number_to_station:
            lowered = name.casefold()
            if lowered == folded or lowered.replace(" ", "") == compact:
                return name
        return None

    def lines_of(self, name):
        """Return the lines serving a station."""
        return self.graph.get_station_lines(name)

    def stations_on_line(self, line):
        """Return names of stations served by the given line."""
        return [name for name in self.number_to_station
                if line in self.graph.station_lines.get(name, [])]

    def all_lines(self):
        """Return a sorted list of every line name in the network."""
        lines = set()
        for station_lines in self.graph.station_lines.values():
            lines.update(station_lines)
        for edge in self.graph.edges():
            lines.add(edge.line)
        return sorted(lines)

    def transfer_stations(self):
        """Return names of stations served by more than one line."""
        return [name for name in self.number_to_station if len(self.lines_of(name)) > 1]

    # ----- data update operations --------------------------------------

    def add_line(self, line, station_names, distances):
        """Add a new line with an ordered station sequence.

        Args:
            line: New line name.
            station_names: Ordered list of station names on the line.
            distances: Distances (meters) between consecutive stations.

        Raises:
            ValueError: On invalid input or if the line already exists.
        """
        if not isinstance(line, str) or not line.strip():
            raise ValueError("line name must be a non-empty string")
        if self.stations_on_line(line):
            raise ValueError(f"line '{line}' already exists")
        if len(station_names) < 2:
            raise ValueError("a line needs at least two stations")
        if len(distances) != len(station_names) - 1:
            raise ValueError("number of distances must equal number of stations minus one")
        for name in station_names:
            self.add_station(name, [line])
        for index, distance in enumerate(distances):
            self.add_connection(station_names[index], station_names[index + 1], distance, line)

    def rename_station(self, old_name, new_name):
        """Rename a station while keeping its connections."""
        number = self.resolve(old_name)
        if new_name in self.station_to_number:
            raise ValueError(f"station '{new_name}' already exists")
        self.number_to_station[number] = new_name
        del self.station_to_number[old_name]
        self.station_to_number[new_name] = number
        self.graph.station_lines[new_name] = self.graph.station_lines.pop(old_name, [])

    def set_station_lines(self, name, lines):
        """Replace the list of lines serving a station."""
        self.resolve(name)
        self.graph.set_station_lines(name, lines)

    def update_distance(self, source_name, dest_name, distance, line=None):
        """Update the distance between two directly connected stations.

        Returns:
            int: Number of edges updated.
        """
        if not isinstance(distance, (int, float)) or isinstance(distance, bool) or distance <= 0:
            raise ValueError(f"distance must be a positive number, got {distance!r}")
        u = self.resolve(source_name)
        v = self.resolve(dest_name)
        count = self.graph.update_edge_weight(u, v, distance, line)
        if count == 0:
            raise ValueError(f"no connection between '{source_name}' and '{dest_name}'")
        return count
