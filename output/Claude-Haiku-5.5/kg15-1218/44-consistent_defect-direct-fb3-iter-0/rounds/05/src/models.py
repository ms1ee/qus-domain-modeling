"""Graph data models and subway network construction.

This module provides:
    * Exception types used across the application.
    * ``Edge``: a weighted edge between two station numbers.
    * ``Graph``: an adjacency-list weighted undirected graph. Station numbers are
      assigned by the caller (see ``SubwayNetwork``), not by ``Graph``.
    * ``SubwayNetwork``: builds the graph from the raw subway data and provides
      station-name lookups, normalisation and fuzzy matching.
"""

import difflib

from data_loader import DATA_FILE_PATH, load_subway_data


# ---------------------------------------------------------------------------
# Exceptions
# ---------------------------------------------------------------------------

class SubwayError(Exception):
    """Base class for all subway application errors."""


class StationNotFoundError(SubwayError):
    """Raised when a station name cannot be resolved to any known station."""


class InputFormatError(SubwayError):
    """Raised when a user query does not follow the expected input format."""


class QueryLogicError(SubwayError):
    """Raised when a query is logically invalid (e.g. identical start and end)."""


class PathNotFoundError(SubwayError):
    """Raised when no path exists between two stations under the given constraints."""


# ---------------------------------------------------------------------------
# Graph primitives
# ---------------------------------------------------------------------------

class _WeightValue(int):
    """Integer edge weight that can be read as an attribute or called as a method.

    ``edge.weight == 500`` and ``edge.weight() == 500`` both evaluate to the
    distance in meters.
    """

    def __call__(self):
        return int(self)


class Edge:
    """A weighted edge between two stations.

    Attributes:
        source: Station number of the origin station.
        dest: Station number of the destination station.
        distance: Distance in meters.
        weight: Edge weight used by shortest-path algorithms (equals the distance).
        line: Name of the subway line the edge belongs to.
    """

    __slots__ = ("source", "dest", "distance", "weight", "line")

    def __init__(self, source, dest, distance, line):
        self.source = source
        self.dest = dest
        self.distance = int(distance)
        self.weight = _WeightValue(self.distance)
        self.line = line

    def __repr__(self):
        return f"Edge({self.source}->{self.dest}, {self.distance}m, {self.line!r})"


class Graph:
    """Weighted undirected graph stored as adjacency lists.

    ``add_edge`` records the connection in both directions, so every adjacency
    list contains the edge as seen from each of its endpoints.
    Station numbers are integers chosen by the caller.

    Attributes:
        station_lines: Mapping of station name to the list of lines serving it.
    """

    def __init__(self):
        self._adj = {}
        self._edge_count = 0
        self.station_lines = {}

    def add_vertex(self, v):
        """Ensure vertex ``v`` exists in the graph."""
        self._adj.setdefault(v, [])

    def has_vertex(self, v):
        """Return True if vertex ``v`` exists in the graph."""
        return v in self._adj

    def set_station_lines(self, station_name, lines):
        """Record the subway lines serving a station.

        Args:
            station_name: Official station name.
            lines: Iterable of line names.
        """
        self.station_lines[station_name] = list(lines)

    def add_edge(self, edge):
        """Add an undirected edge, creating its endpoints if necessary.

        The edge is stored in the adjacency list of its source and, as a reverse
        edge, in the adjacency list of its destination.

        Args:
            edge: An ``Edge`` instance.

        Raises:
            TypeError: If ``edge`` is not an ``Edge``.
        """
        if not isinstance(edge, Edge):
            raise TypeError("add_edge expects an Edge instance")
        self.add_vertex(edge.source)
        self.add_vertex(edge.dest)
        self._adj[edge.source].append(edge)
        if edge.source != edge.dest:
            self._adj[edge.dest].append(Edge(edge.dest, edge.source, edge.distance, edge.line))
        self._edge_count += 1

    def adj(self, v):
        """Return the list of edges incident to vertex ``v`` (empty if unknown)."""
        return self._adj.get(v, [])

    def vertices(self):
        """Return a list of all vertex numbers."""
        return list(self._adj.keys())

    def edges(self):
        """Yield every edge in the graph once per adjacency entry."""
        for edge_list in self._adj.values():
            for edge in edge_list:
                yield edge

    @property
    def num_vertices(self):
        """Number of vertices."""
        return len(self._adj)

    @property
    def num_edges(self):
        """Number of logical (undirected) edges added."""
        return self._edge_count


# ---------------------------------------------------------------------------
# Subway network
# ---------------------------------------------------------------------------

def _normalize_name(name):
    """Normalise a station name for matching.

    Removes all whitespace, lowercases the text and strips a trailing Chinese
    "站" (station) suffix, so "Tiananmen West", "tiananmen west" and
    "Tiananmen West Station" all compare equal where applicable.
    """
    text = "".join(str(name).split()).lower()
    if len(text) > 1 and text.endswith("站"):
        text = text[:-1]
    return text


class SubwayNetwork:
    """Subway network model built from the raw subway data dictionary.

    Attributes:
        graph: The ``Graph`` containing all stations and connections.
        station_to_number: Mapping of station name to station number.
        number_to_name: Mapping of station number to station name.
        line_stations: Mapping of line name to the ordered list of station names
            served by that line (derived from connections).
    """

    def __init__(self, data):
        if not isinstance(data, dict):
            raise ValueError("Subway data must be a dictionary")

        self.graph = Graph()
        self.station_to_number = {}
        self.number_to_name = {}
        self.line_stations = {}
        self._norm_index = {}

        # Collect station names and their lines (stations first, then connections).
        lines_of = {}
        for entry in data.get("stations", []):
            try:
                name = str(entry["name"]).strip()
            except (KeyError, TypeError) as exc:
                raise ValueError(f"Malformed station entry: {entry!r}") from exc
            station_lines = lines_of.setdefault(name, [])
            for line in entry.get("lines", []):
                if line not in station_lines:
                    station_lines.append(line)

        connections = data.get("connections", [])
        for conn in connections:
            try:
                src = str(conn["source"]).strip()
                dst = str(conn["dest"]).strip()
                line = conn["line"]
            except (KeyError, TypeError) as exc:
                raise ValueError(f"Malformed connection entry: {conn!r}") from exc
            for name in (src, dst):
                station_lines = lines_of.setdefault(name, [])
                if line not in station_lines:
                    station_lines.append(line)

        # Assign station numbers in first-seen order.
        for number, name in enumerate(lines_of):
            self.station_to_number[name] = number
            self.number_to_name[number] = name
            self.graph.add_vertex(number)
            self.graph.set_station_lines(name, lines_of[name])
            self._norm_index.setdefault(_normalize_name(name), name)

        # Build edges from the listed connections.
        for conn in connections:
            src = str(conn["source"]).strip()
            dst = str(conn["dest"]).strip()
            line = conn["line"]
            try:
                distance = int(conn["distance"])
            except (TypeError, ValueError) as exc:
                raise ValueError(f"Invalid distance in connection: {conn!r}") from exc
            self.graph.add_edge(
                Edge(self.station_to_number[src], self.station_to_number[dst], distance, line)
            )
            ordered = self.line_stations.setdefault(line, [])
            for name in (src, dst):
                if name not in ordered:
                    ordered.append(name)

    # -- lookups -----------------------------------------------------------

    def number_of(self, name):
        """Return the station number for an official station name.

        Raises:
            StationNotFoundError: If the name is unknown.
        """
        try:
            return self.station_to_number[name]
        except KeyError:
            raise StationNotFoundError(f"Station '{name}' does not exist") from None

    def name_of(self, number):
        """Return the station name for a station number."""
        return self.number_to_name[number]

    def lines_of(self, name):
        """Return the list of lines serving the named station."""
        return list(self.graph.station_lines.get(name, []))

    def all_lines(self):
        """Return a sorted list of all line names in the network."""
        names = set(self.line_stations.keys())
        for lines in self.graph.station_lines.values():
            names.update(lines)
        return sorted(names)

    def transfer_stations(self):
        """Return the names of stations served by more than one line."""
        return [name for name, lines in self.graph.station_lines.items() if len(lines) > 1]

    def match_station(self, query):
        """Resolve a user-supplied station name to an official station name.

        Exact matches (after normalisation) are returned directly. Otherwise the
        nearest station by string similarity is returned.

        Args:
            query: The name typed by the user.

        Returns:
            tuple[str, bool]: (official station name, True if matched exactly).

        Raises:
            StationNotFoundError: If no station is similar enough to the query.
        """
        normalized = _normalize_name(query)
        if not normalized:
            raise StationNotFoundError("Station name is empty")
        if normalized in self._norm_index:
            return self._norm_index[normalized], True
        candidates = difflib.get_close_matches(
            normalized, list(self._norm_index.keys()), n=1, cutoff=0.5
        )
        if candidates:
            return self._norm_index[candidates[0]], False
        raise StationNotFoundError(f"Station '{query}' does not exist, please check the station name")


def load_network(path=DATA_FILE_PATH):
    """Load the subway data file and build a ``SubwayNetwork``.

    Args:
        path: Path to the subway data JSON file.

    Returns:
        SubwayNetwork: The constructed network model.
    """
    return SubwayNetwork(load_subway_data(path))
