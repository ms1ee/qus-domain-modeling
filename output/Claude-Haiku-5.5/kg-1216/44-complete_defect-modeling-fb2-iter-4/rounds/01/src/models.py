"""Graph data structures modelling the Beijing Subway network.

Stations are identified by integer numbers inside the graph. The numbers are
assigned by the caller (see ``build_graph``), not by ``Graph`` itself. Edges may
reference any caller-assigned number; the graph adapts its adjacency storage.
"""

import sys


class Edge:
    """An undirected, weighted connection between two stations on one subway line.

    Attributes:
        source: station number of one endpoint.
        dest: station number of the other endpoint.
        distance: physical distance in meters (also used as the edge weight).
        line: name of the subway line the connection belongs to.
    """

    __slots__ = ("source", "dest", "distance", "line")

    def __init__(self, source, dest, distance, line):
        value = float(distance)
        if value < 0:
            raise ValueError("Edge distance must be non-negative")
        self.source = source
        self.dest = dest
        self.distance = value
        self.line = line

    @property
    def weight(self):
        """Edge weight used by shortest path algorithms (equals the distance in meters)."""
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
        raise ValueError(f"Vertex {vertex} is not an endpoint of this edge")

    def __repr__(self):
        return f"Edge({self.source}, {self.dest}, {self.distance}, {self.line!r})"


class Graph:
    """Weighted undirected graph of subway stations.

    Adjacency lists are stored per station number. Every edge is stored in the
    adjacency lists of both of its endpoints.

    Attributes:
        station_to_number: dict mapping station name -> station number.
        station_lines: dict mapping station name -> list of line names it belongs to.
    """

    def __init__(self):
        self.station_to_number = {}
        self.station_lines = {}
        self._adjacency = {}
        self._edges = []
        self._next_number = 0

    # ------------------------------------------------------------------
    # Station management
    # ------------------------------------------------------------------
    def register_station(self, name, number):
        """Register a station name under a caller-assigned station number.

        Raises:
            ValueError: if the name or number is already bound to a different station.
        """
        if name in self.station_to_number:
            if self.station_to_number[name] == number:
                return
            raise ValueError(f"Station '{name}' is already registered with another number")
        if number in self._number_set():
            raise ValueError(f"Station number {number} is already in use")
        self.station_to_number[name] = number
        self.station_lines.setdefault(name, [])
        self._ensure_number(number)

    def _number_set(self):
        """Return the set of all known station numbers."""
        numbers = set(self._adjacency.keys())
        numbers.update(self.station_to_number.values())
        return numbers

    def _ensure_number(self, number):
        """Make sure a station number has adjacency storage and advance the counter."""
        self._adjacency.setdefault(number, [])
        if isinstance(number, int):
            self._next_number = max(self._next_number, number + 1)

    def set_station_lines(self, station_name, lines):
        """Set (replace) the list of lines a station belongs to, without duplicates."""
        unique = []
        for line in lines:
            if line not in unique:
                unique.append(line)
        self.station_lines[station_name] = unique

    def has_station(self, name):
        """Return True if a station with this name exists."""
        return name in self.station_to_number

    def has_number(self, number):
        """Return True if a station number is known to the graph."""
        return number in self._adjacency or number in self.station_to_number.values()

    def number_of(self, name):
        """Return the station number of a station name.

        Raises:
            KeyError: if the station is unknown.
        """
        return self.station_to_number[name]

    def name_of(self, number):
        """Return the station name of a station number.

        Raises:
            KeyError: if the number is unknown.
        """
        for name, value in self.station_to_number.items():
            if value == number:
                return name
        raise KeyError(number)

    def stations(self):
        """Return all station names in registration order."""
        return list(self.station_to_number.keys())

    def lines_of(self, name):
        """Return the list of lines a station belongs to."""
        return list(self.station_lines.get(name, []))

    def transfer_stations(self):
        """Return names of stations that belong to more than one line."""
        return [name for name in self.stations() if len(self.lines_of(name)) > 1]

    def lines(self):
        """Return the sorted list of all line names known to the graph."""
        names = set()
        for edge in self._edges:
            names.add(edge.line)
        for line_list in self.station_lines.values():
            names.update(line_list)
        return sorted(names)

    # ------------------------------------------------------------------
    # Edge management
    # ------------------------------------------------------------------
    def add_edge(self, edge):
        """Add an undirected edge to the graph.

        Endpoint numbers are assigned by the caller; unknown numbers are accepted
        and get their own adjacency storage.
        """
        self._ensure_number(edge.source)
        self._ensure_number(edge.dest)
        self._adjacency[edge.source].append(edge)
        if edge.dest != edge.source:
            self._adjacency[edge.dest].append(edge)
        self._edges.append(edge)

    def neighbors(self, number):
        """Return the list of edges incident to a station number."""
        return list(self._adjacency.get(number, []))

    def edges(self):
        """Return all edges of the graph (each edge once)."""
        return list(self._edges)

    def find_edges(self, number_a, number_b):
        """Return all edges directly connecting two station numbers."""
        return [edge for edge in self._adjacency.get(number_a, []) if edge.other(number_a) == number_b]

    @property
    def station_count(self):
        """Number of stations in the graph."""
        return len(self.station_to_number)

    @property
    def edge_count(self):
        """Number of edges in the graph."""
        return len(self._edges)

    @property
    def memory_usage_mb(self):
        """Approximate memory footprint of the graph data structures in megabytes."""
        size = sys.getsizeof(self.station_to_number) + sys.getsizeof(self.station_lines)
        size += sys.getsizeof(self._adjacency)
        for name in self.station_to_number:
            size += sys.getsizeof(name)
        for edge in self._edges:
            size += sys.getsizeof(edge)
        for adjacency_list in self._adjacency.values():
            size += sys.getsizeof(adjacency_list)
        return size / (1024.0 * 1024.0)

    # ------------------------------------------------------------------
    # Data update mechanisms
    # ------------------------------------------------------------------
    def update_distance(self, name_a, name_b, distance):
        """Update the distance of every edge between two stations.

        Returns:
            int: number of edges updated.

        Raises:
            KeyError: if the stations are unknown or not directly connected.
            ValueError: if the distance is negative.
        """
        value = float(distance)
        if value < 0:
            raise ValueError("Distance must be non-negative")
        number_a = self.number_of(name_a)
        number_b = self.number_of(name_b)
        edges = self.find_edges(number_a, number_b)
        if not edges:
            raise KeyError(f"No connection between '{name_a}' and '{name_b}'")
        for edge in edges:
            edge.distance = value
        return len(edges)

    def rename_station(self, old_name, new_name):
        """Rename a station while keeping its number and connections.

        Raises:
            KeyError: if the old station does not exist.
            ValueError: if the new name is empty or already used.
        """
        new_name = str(new_name).strip()
        if not new_name:
            raise ValueError("New station name must not be empty")
        if old_name == new_name:
            return
        if new_name in self.station_to_number:
            raise ValueError(f"Station '{new_name}' already exists")
        number = self.station_to_number.pop(old_name)
        self.station_to_number[new_name] = number
        self.station_lines[new_name] = self.station_lines.pop(old_name, [])

    def add_line(self, line_name, station_names, distances):
        """Add a new line through an ordered list of stations.

        Unknown stations are registered as new stations. ``distances[i]`` is the
        distance in meters between ``station_names[i]`` and ``station_names[i + 1]``.

        Raises:
            ValueError: on invalid input or if the line already exists.
        """
        line_name = str(line_name).strip()
        if not line_name:
            raise ValueError("Line name must not be empty")
        if line_name in self.lines():
            raise ValueError(f"Line '{line_name}' already exists")
        if len(station_names) < 2:
            raise ValueError("A line needs at least two stations")
        if len(distances) != len(station_names) - 1:
            raise ValueError("Number of distances must be one less than number of stations")

        for name in station_names:
            if name not in self.station_to_number:
                self.register_station(name, self._next_number)
            if line_name not in self.station_lines.setdefault(name, []):
                self.station_lines[name].append(line_name)

        numbers = [self.number_of(name) for name in station_names]
        for index, distance in enumerate(distances):
            self.add_edge(Edge(numbers[index], numbers[index + 1], distance, line_name))


def build_graph(data):
    """Build a Graph from the parsed subway dataset.

    Station numbers are assigned here (the caller) in order of first appearance.
    A station's lines are the union of the lines listed for it and the lines of
    the connections touching it.

    Args:
        data: dict with 'stations' and 'connections' lists.

    Returns:
        Graph: the populated weighted undirected graph.
    """
    graph = Graph()
    order = []
    lines_by_station = {}

    def ensure(name):
        if name not in lines_by_station:
            lines_by_station[name] = []
            order.append(name)
        return name

    for station in data.get("stations", []):
        name = ensure(str(station["name"]).strip())
        for line in station.get("lines", []):
            if line not in lines_by_station[name]:
                lines_by_station[name].append(line)

    connections = []
    for connection in data.get("connections", []):
        source = ensure(str(connection["source"]).strip())
        dest = ensure(str(connection["dest"]).strip())
        line = connection["line"]
        for name in (source, dest):
            if line not in lines_by_station[name]:
                lines_by_station[name].append(line)
        connections.append((source, dest, connection["distance"], line))

    for number, name in enumerate(order):
        graph.register_station(name, number)
    for name in order:
        graph.set_station_lines(name, lines_by_station[name])
    for source, dest, distance, line in connections:
        graph.add_edge(Edge(graph.number_of(source), graph.number_of(dest), distance, line))
    return graph
