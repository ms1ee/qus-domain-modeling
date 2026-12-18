"""Graph data structures for the Beijing Subway network.

The network is a weighted undirected graph. Stations are identified by
integer numbers that are assigned by the caller (typically DataManager);
the Graph only keeps the name <-> number mapping and the adjacency lists.
"""


class Edge:
    """A weighted, undirected connection between two stations.

    Attributes:
        source: Station number of one endpoint.
        dest: Station number of the other endpoint.
        distance: Physical distance in meters.
        line: Name of the subway line this connection belongs to.
    """

    __slots__ = ("source", "dest", "distance", "line")

    def __init__(self, source, dest, distance, line):
        if distance < 0:
            raise ValueError("Edge distance must be non-negative")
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
            ValueError: If ``vertex`` is not an endpoint of this edge.
        """
        if vertex == self.source:
            return self.dest
        if vertex == self.dest:
            return self.source
        raise ValueError(f"Vertex {vertex} is not an endpoint of this edge")

    def __repr__(self):
        return f"Edge({self.source}, {self.dest}, {self.distance}, {self.line!r})"


class Graph:
    """Weighted undirected graph of subway stations.

    Attributes:
        station_to_number: dict mapping station name -> station number.
        number_to_station: dict mapping station number -> station name.
        station_lines: dict mapping station name -> list of line names.
        adjacency: dict mapping station number -> list of incident Edge objects.
    """

    def __init__(self):
        self.station_to_number = {}
        self.number_to_station = {}
        self.station_lines = {}
        self._adj = {}
        self._edges = []

    # ----------------------------------------------------------- stations
    def add_station(self, station_name, station_number):
        """Register a station with the given name and number."""
        if station_name in self.station_to_number:
            raise ValueError(f"Station '{station_name}' already exists")
        if station_number in self.number_to_station:
            raise ValueError(f"Station number {station_number} already in use")
        self.station_to_number[station_name] = station_number
        self.number_to_station[station_number] = station_name
        self.station_lines.setdefault(station_name, [])
        self._adj.setdefault(station_number, [])
        return station_number

    def has_station(self, station_name):
        """Return True if a station with this exact name exists."""
        return station_name in self.station_to_number

    def number_of(self, station_name):
        """Return the number of a station. Raises KeyError if unknown."""
        return self.station_to_number[station_name]

    def name_of(self, station_number):
        """Return the name of a station number. Raises KeyError if unknown."""
        return self.number_to_station[station_number]

    def next_number(self):
        """Return an unused station number (max existing + 1, or 0)."""
        return max(self.number_to_station, default=-1) + 1

    def set_station_lines(self, station_name, lines):
        """Set the (de-duplicated, order-preserving) list of lines of a station."""
        if station_name not in self.station_to_number:
            raise KeyError(f"Unknown station '{station_name}'")
        unique = []
        for line in lines:
            if line not in unique:
                unique.append(line)
        self.station_lines[station_name] = unique

    def rename_station(self, old_name, new_name):
        """Rename a station while keeping its number and edges."""
        if old_name not in self.station_to_number:
            raise KeyError(f"Unknown station '{old_name}'")
        if new_name in self.station_to_number and new_name != old_name:
            raise ValueError(f"Station '{new_name}' already exists")
        number = self.station_to_number.pop(old_name)
        lines = self.station_lines.pop(old_name, [])
        self.station_to_number[new_name] = number
        self.number_to_station[number] = new_name
        self.station_lines[new_name] = lines

    def nodes(self):
        """Return the sorted list of station numbers."""
        return sorted(self.number_to_station)

    @property
    def node_count(self):
        """Number of stations in the graph."""
        return len(self.number_to_station)

    # -------------------------------------------------------------- edges
    def add_edge(self, edge):
        """Add an undirected edge between two registered stations."""
        for endpoint in (edge.source, edge.dest):
            if endpoint not in self._adj:
                raise KeyError(f"Station number {endpoint} is not registered in the graph")
        self._adj[edge.source].append(edge)
        if edge.dest != edge.source:
            self._adj[edge.dest].append(edge)
        self._edges.append(edge)

    def adjacent(self, station_number):
        """Return the list of edges incident to a station."""
        return self._adj.get(station_number, [])

    def edges(self):
        """Return a copy of the list of all (unique) edges."""
        return list(self._edges)

    @property
    def edge_count(self):
        """Number of unique edges in the graph."""
        return len(self._edges)

    def find_edges(self, number_a, number_b):
        """Return all edges directly connecting two stations."""
        return [e for e in self._adj.get(number_a, []) if e.other(number_a) == number_b]

    def connected_components(self):
        """Return the connected components as sorted lists of station numbers."""
        seen = set()
        components = []
        for start in self.nodes():
            if start in seen:
                continue
            component = []
            stack = [start]
            seen.add(start)
            while stack:
                vertex = stack.pop()
                component.append(vertex)
                for edge in self._adj.get(vertex, []):
                    neighbour = edge.other(vertex)
                    if neighbour not in seen:
                        seen.add(neighbour)
                        stack.append(neighbour)
            components.append(sorted(component))
        return components
