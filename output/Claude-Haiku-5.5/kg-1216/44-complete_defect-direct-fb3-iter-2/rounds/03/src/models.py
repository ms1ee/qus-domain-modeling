"""Graph data structures and the subway network model.

Station numbers (vertices of the graph) are assigned by the caller, here by
SubwayNetwork / build_network. Transfer stations are simply stations that
appear on more than one line; changing lines is modelled in the pathfinding
module.
"""

import difflib


class StationNotFoundError(Exception):
    """Raised when a station name cannot be matched to a known station."""

    def __init__(self, name, suggestions=None):
        self.name = name
        self.suggestions = list(suggestions or [])
        super().__init__(f"station '{name}' does not exist")


class Edge:
    """An undirected weighted edge between two station numbers.

    Attributes:
        source: station number of one endpoint.
        dest: station number of the other endpoint.
        distance: physical distance in meters.
        line: name of the subway line the edge belongs to.
    """

    __slots__ = ("source", "dest", "distance", "line")

    def __init__(self, source, dest, distance, line):
        self.source = source
        self.dest = dest
        self.distance = distance
        self.line = line

    @property
    def weight(self):
        """Edge weight used by shortest-path algorithms (equal to distance)."""
        return self.distance

    def other(self, vertex):
        """Return the endpoint opposite to *vertex*."""
        if vertex == self.source:
            return self.dest
        if vertex == self.dest:
            return self.source
        raise ValueError(f"vertex {vertex} is not an endpoint of {self!r}")

    def __repr__(self):
        return f"Edge({self.source}, {self.dest}, {self.distance}, {self.line!r})"


class Graph:
    """Weighted undirected graph with adjacency lists.

    Attributes:
        station_lines: dict mapping station name -> list of line names.
    """

    def __init__(self):
        self._adj = {}          # station number -> list[Edge]
        self._edges = []        # all edges, each stored once
        self.station_lines = {}  # station name -> list[str]

    # ----- vertices -------------------------------------------------------
    def add_vertex(self, v):
        """Add vertex *v* if it does not exist yet."""
        self._adj.setdefault(v, [])

    def has_vertex(self, v):
        return v in self._adj

    def vertices(self):
        return list(self._adj.keys())

    @property
    def num_vertices(self):
        return len(self._adj)

    # ----- edges ----------------------------------------------------------
    def add_edge(self, edge):
        """Add an undirected edge, creating endpoints when necessary."""
        self.add_vertex(edge.source)
        self.add_vertex(edge.dest)
        self._adj[edge.source].append(edge)
        if edge.dest != edge.source:
            self._adj[edge.dest].append(edge)
        self._edges.append(edge)

    def adj(self, v):
        """Return the list of edges incident to *v* (empty if unknown)."""
        return self._adj.get(v, [])

    def degree(self, v):
        return len(self.adj(v))

    def edges(self):
        """Return a copy of the list of all edges."""
        return list(self._edges)

    @property
    def num_edges(self):
        return len(self._edges)

    # ----- station line information --------------------------------------
    def set_station_lines(self, station_name, lines):
        """Replace the list of lines serving *station_name* (duplicates removed)."""
        unique = []
        for line in lines:
            line = str(line).strip()
            if line and line not in unique:
                unique.append(line)
        self.station_lines[station_name] = unique

    def add_station_line(self, station_name, line):
        """Register *line* for *station_name* if it is not already present."""
        lines = self.station_lines.setdefault(station_name, [])
        if line not in lines:
            lines.append(line)

    def lines_of(self, station_name):
        """Return a copy of the list of lines serving *station_name*."""
        return list(self.station_lines.get(station_name, []))


def _clean_name(value):
    """Normalise a station/line name: collapse whitespace and strip ends."""
    if value is None:
        raise ValueError("name must not be empty")
    cleaned = " ".join(str(value).split())
    if not cleaned:
        raise ValueError("name must not be empty")
    return cleaned


class SubwayNetwork:
    """Subway network: the graph plus the station name <-> number mapping.

    Attributes:
        graph: the Graph instance.
        station_to_number: dict station name -> station number.
        number_to_station: dict station number -> station name.
    """

    def __init__(self):
        self.graph = Graph()
        self.station_to_number = {}
        self.number_to_station = {}

    def add_station(self, name):
        """Register a station name and return its number (idempotent)."""
        if name in self.station_to_number:
            return self.station_to_number[name]
        number = len(self.station_to_number)
        self.station_to_number[name] = number
        self.number_to_station[number] = name
        self.graph.add_vertex(number)
        return number

    def number_of(self, name):
        return self.station_to_number[name]

    def name_of(self, number):
        return self.number_to_station[number]

    def station_names(self):
        """Return all station names sorted alphabetically."""
        return sorted(self.station_to_number)

    def lines_of(self, name):
        return self.graph.lines_of(name)

    def line_names(self):
        """Return all line names known to the network, sorted."""
        lines = set()
        for names in self.graph.station_lines.values():
            lines.update(names)
        for edge in self.graph.edges():
            lines.add(edge.line)
        return sorted(lines)

    def resolve_station(self, name):
        """Standardise a user-supplied station name.

        Matching order: exact name, name with/without the trailing '站',
        case-insensitive match. Otherwise StationNotFoundError is raised with
        close-match suggestions.
        """
        if not isinstance(name, str):
            raise StationNotFoundError(str(name))
        cleaned = " ".join(name.split())
        if cleaned in self.station_to_number:
            return cleaned
        candidates = []
        if cleaned.endswith("站"):
            candidates.append(cleaned[:-1].strip())
        else:
            candidates.append(cleaned + "站")
        for candidate in candidates:
            if candidate in self.station_to_number:
                return candidate
        names = self.station_names()
        lowered = {n.lower(): n for n in names}
        if cleaned.lower() in lowered:
            return lowered[cleaned.lower()]
        suggestions = difflib.get_close_matches(cleaned, names, n=3, cutoff=0.6)
        raise StationNotFoundError(cleaned, suggestions)


def build_network(data):
    """Build a SubwayNetwork from the raw dataset dictionary.

    Station numbers are assigned in order of first appearance: first the
    entries of 'stations', then any station only mentioned in 'connections'.

    Raises:
        ValueError / KeyError / TypeError: if the data is malformed.
    """
    if not isinstance(data, dict):
        raise TypeError("subway data must be a dictionary")
    network = SubwayNetwork()

    for station in data.get("stations", []):
        name = _clean_name(station.get("name"))
        network.add_station(name)
        network.graph.set_station_lines(name, station.get("lines", []))

    for conn in data.get("connections", []):
        src = _clean_name(conn.get("source"))
        dst = _clean_name(conn.get("dest"))
        line = _clean_name(conn.get("line"))
        distance = int(conn["distance"])
        if src == dst:
            continue  # self loops carry no travel information
        src_num = network.add_station(src)
        dst_num = network.add_station(dst)
        network.graph.add_station_line(src, line)
        network.graph.add_station_line(dst, line)
        network.graph.add_edge(Edge(src_num, dst_num, distance, line))

    return network
