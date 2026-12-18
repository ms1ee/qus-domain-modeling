"""
Graph models for the Beijing Subway network.

Contains:
  - Edge: a weighted, undirected connection between two station numbers.
  - Graph: adjacency-list weighted undirected graph. Station numbers are
    assigned by the caller (see ``build_network``), not by the graph.
  - SubwayNetwork: bundles the graph with name/number mappings and
    station name standardization helpers.
  - build_network: constructs a SubwayNetwork from the dataset dictionary.
"""

import difflib


class Edge:
    """A weighted, undirected connection between two stations."""

    __slots__ = ("source", "dest", "weight", "line")

    def __init__(self, source, dest, distance, line):
        """
        Args:
            source: Station number of one endpoint.
            dest: Station number of the other endpoint.
            distance: Actual inter-station distance in meters (also the weight).
            line: Name of the subway line this connection belongs to.
        """
        self.source = source
        self.dest = dest
        self.weight = distance
        self.line = line

    @property
    def distance(self):
        """Alias of ``weight`` (distance in meters)."""
        return self.weight

    def other(self, vertex):
        """Return the endpoint opposite to ``vertex``."""
        if vertex == self.source:
            return self.dest
        if vertex == self.dest:
            return self.source
        raise ValueError(f"vertex {vertex} is not an endpoint of this edge")

    def __repr__(self):
        return f"Edge({self.source}, {self.dest}, {self.weight}, {self.line!r})"


class Graph:
    """Weighted undirected graph stored as adjacency lists."""

    def __init__(self):
        self._adj = {}
        self._edges = []
        # Mapping of station name -> list of line names.
        self.station_lines = {}

    def add_vertex(self, vertex):
        """Ensure a vertex (station number) exists in the graph."""
        self._adj.setdefault(vertex, [])

    def add_edge(self, edge):
        """Add an undirected edge, registering both endpoints if needed."""
        self.add_vertex(edge.source)
        self.add_vertex(edge.dest)
        self._adj[edge.source].append(edge)
        if edge.dest != edge.source:
            self._adj[edge.dest].append(edge)
        self._edges.append(edge)

    def adjacent(self, vertex):
        """Return the list of edges incident to ``vertex``."""
        return self._adj.get(vertex, [])

    def vertices(self):
        """Return the list of all vertex (station) numbers."""
        return list(self._adj.keys())

    def edges(self):
        """Return the list of all edges (each undirected edge appears once)."""
        return list(self._edges)

    @property
    def num_vertices(self):
        return len(self._adj)

    @property
    def num_edges(self):
        return len(self._edges)

    def has_vertex(self, vertex):
        return vertex in self._adj

    def set_station_lines(self, station_name, lines):
        """Record the list of lines serving a station (keyed by station name)."""
        self.station_lines[station_name] = list(lines)


class SubwayNetwork:
    """Graph plus station name/number mappings and name standardization."""

    def __init__(self, graph, station_to_number, number_to_name):
        self.graph = graph
        self.station_to_number = dict(station_to_number)
        self.number_to_name = list(number_to_name)
        self._folded = {}
        for name in self.number_to_name:
            self._folded.setdefault(name.casefold(), name)

    def number_of(self, name):
        """Return the station number for a standardized name, or None."""
        return self.station_to_number.get(name)

    def name_of(self, number):
        """Return the standardized station name for a station number."""
        return self.number_to_name[number]

    def lines_of(self, name):
        """Return the list of lines serving the named station."""
        return list(self.graph.station_lines.get(name, []))

    def station_names(self):
        """Return all station names sorted alphabetically."""
        return sorted(self.number_to_name)

    def all_lines(self):
        """Return the sorted set of all line names in the network."""
        lines = set()
        for station_lines in self.graph.station_lines.values():
            lines.update(station_lines)
        return sorted(lines)

    def resolve_name(self, raw):
        """
        Standardize user input to an official station name.

        Matching is done on the stripped input first (exact match), then
        case-insensitively. Returns None if no unique station matches.
        """
        if not isinstance(raw, str):
            return None
        name = raw.strip()
        if not name:
            return None
        if name in self.station_to_number:
            return name
        return self._folded.get(name.casefold())

    def suggest(self, raw, limit=3):
        """Return up to ``limit`` official station names similar to ``raw``."""
        if not isinstance(raw, str) or not raw.strip():
            return []
        matches = difflib.get_close_matches(
            raw.strip().casefold(), list(self._folded.keys()), n=limit, cutoff=0.6
        )
        return [self._folded[m] for m in matches]


def build_network(data):
    """
    Build a SubwayNetwork from the dataset dictionary.

    Station numbers are assigned here (the caller) in order of first
    appearance: stations list first, then any station referenced only by a
    connection.

    Args:
        data: dict with ``stations`` and ``connections`` lists.

    Returns:
        SubwayNetwork: the constructed network.
    """
    graph = Graph()
    station_to_number = {}
    number_to_name = []
    lines_map = {}

    def register(name):
        if name not in station_to_number:
            number = len(number_to_name)
            station_to_number[name] = number
            number_to_name.append(name)
            graph.add_vertex(number)
        return station_to_number[name]

    def add_line_to_station(name, line):
        lines = lines_map.setdefault(name, [])
        if line not in lines:
            lines.append(line)

    for station in data.get("stations", []):
        name = station["name"]
        register(name)
        lines_map.setdefault(name, [])
        for line in station.get("lines", []):
            add_line_to_station(name, line)

    for conn in data.get("connections", []):
        src_name = conn["source"]
        dst_name = conn["dest"]
        line = conn["line"]
        src = register(src_name)
        dst = register(dst_name)
        add_line_to_station(src_name, line)
        add_line_to_station(dst_name, line)
        graph.add_edge(Edge(src, dst, int(conn["distance"]), line))

    for name, lines in lines_map.items():
        graph.set_station_lines(name, lines)

    return SubwayNetwork(graph, station_to_number, number_to_name)
