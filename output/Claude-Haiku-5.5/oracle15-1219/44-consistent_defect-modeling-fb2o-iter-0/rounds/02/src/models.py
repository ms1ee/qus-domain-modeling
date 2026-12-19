"""
Graph and network models for the Beijing Subway system.

The subway network is modelled as a weighted undirected graph (PRD section
3.2): every track section can be travelled in both directions. Vertices are
station numbers (string identifiers assigned by the caller, e.g.
``SubwayNetwork``). ``Graph.add_edge`` stores an edge in both directions so
that ``adjacent(a)`` yields the edge from ``a`` to ``b`` and ``adjacent(b)``
yields the edge from ``b`` to ``a``. Duplicate track sections (same two
stations and same line) are stored only once.
"""

from __future__ import annotations

import difflib
import unicodedata


class Edge:
    """A weighted connection between two stations, as traversed from ``source``.

    Attributes:
        source: Station number of the origin station of this traversal.
        dest: Station number of the destination station of this traversal.
        distance: Physical distance in meters (also used as the edge weight).
        line: Name of the subway line operating this connection.
    """

    __slots__ = ("source", "dest", "distance", "line")

    def __init__(self, source: str, dest: str, distance: int, line: str) -> None:
        self.source = source
        self.dest = dest
        self.distance = int(distance)
        self.line = line

    @property
    def weight(self) -> int:
        """Edge weight used by shortest path algorithms (equals the distance)."""
        return self.distance

    def __repr__(self) -> str:
        return f"Edge({self.source!r} -> {self.dest!r}, {self.distance} m, {self.line!r})"


class Graph:
    """Weighted undirected graph implemented with adjacency lists.

    Vertices are station numbers. Each undirected connection is kept as two
    traversal edges (one per direction). ``station_lines`` maps station names
    to the list of lines serving that station, which is used to detect
    transfers.
    """

    def __init__(self) -> None:
        self._adjacency: dict[str, list[Edge]] = {}
        self._track_keys: set = set()
        self.station_lines: dict[str, list[str]] = {}

    # ------------------------------------------------------------------ vertices
    def add_vertex(self, number: str) -> None:
        """Add a vertex (station number) if it does not exist yet."""
        self._adjacency.setdefault(number, [])

    def has_vertex(self, number: str) -> bool:
        """Return True if the station number is a vertex of the graph."""
        return number in self._adjacency

    def vertices(self) -> list[str]:
        """Return all station numbers in the graph."""
        return list(self._adjacency.keys())

    def num_vertices(self) -> int:
        """Return the number of vertices."""
        return len(self._adjacency)

    # --------------------------------------------------------------- station data
    def set_station_lines(self, station_name: str, lines: list[str]) -> None:
        """Set the lines serving a station, removing duplicate line names."""
        unique: list[str] = []
        for line in lines:
            if line not in unique:
                unique.append(line)
        self.station_lines[station_name] = unique

    def lines_of(self, station_name: str) -> list[str]:
        """Return a copy of the list of lines serving a station."""
        return list(self.station_lines.get(station_name, []))

    # ---------------------------------------------------------------------- edges
    def add_edge(self, edge: Edge) -> None:
        """Add an undirected connection between ``edge.source`` and ``edge.dest``.

        The connection is traversable in both directions. Adding the same
        station pair on the same line again has no effect.
        """
        if not isinstance(edge, Edge):
            raise TypeError("edge must be an Edge instance")
        key = (min(edge.source, edge.dest), max(edge.source, edge.dest), edge.line)
        if key in self._track_keys:
            return
        self._track_keys.add(key)
        self.add_vertex(edge.source)
        self.add_vertex(edge.dest)
        self._adjacency[edge.source].append(edge)
        if edge.dest != edge.source:
            self._adjacency[edge.dest].append(Edge(edge.dest, edge.source, edge.distance, edge.line))

    def adjacent(self, number: str) -> list[Edge]:
        """Return the traversable edges leaving a station number."""
        return self._adjacency.get(number, [])

    def edges(self) -> list[Edge]:
        """Return all traversal edges of the graph (both directions)."""
        result: list[Edge] = []
        for edge_list in self._adjacency.values():
            result.extend(edge_list)
        return result

    def num_edges(self) -> int:
        """Return the number of undirected connections in the graph."""
        return len(self._track_keys)


class SubwayNetwork:
    """Subway network built from the raw dataset.

    Attributes:
        data_source: Name of the data source file.
        version: Version string of the dataset.
        graph: The ``Graph`` instance holding stations and connections.
        name_to_number: Mapping from official station name to station number.
        number_to_name: Mapping from station number to official station name.
        lines: Ordered list of all subway line names found in the data.
        skipped_connections: Connections that could not be added (unknown
            station or invalid record).
    """

    def __init__(self, data: dict, data_source: str = "subway_data.json", version: str = "1.0") -> None:
        self.data_source = data_source
        self.version = version
        self.graph = Graph()
        self.name_to_number: dict[str, str] = {}
        self.number_to_name: dict[str, str] = {}
        self.lines: list[str] = []
        self.skipped_connections: list[dict] = []
        self._normalized_names: dict[str, str] = {}
        self._build(data)

    # ----------------------------------------------------------------- building
    @staticmethod
    def normalize(name: str) -> str:
        """Normalize a station name for lenient matching (case, spaces, punctuation)."""
        text = unicodedata.normalize("NFKC", str(name)).strip().lower()
        return "".join(ch for ch in text if ch.isalnum())

    def _register_line(self, line: str) -> None:
        if line and line not in self.lines:
            self.lines.append(line)

    def _build(self, data: dict) -> None:
        """Create station numbers, vertices, and undirected edges from raw data."""
        for station in data.get("stations", []):
            name = station.get("name")
            if not name:
                continue
            station_lines = list(station.get("lines", []))
            if name not in self.name_to_number:
                number = f"S{len(self.name_to_number) + 1:03d}"
                self.name_to_number[name] = number
                self.number_to_name[number] = name
                self.graph.add_vertex(number)
                self._normalized_names.setdefault(self.normalize(name), name)
            merged = self.graph.lines_of(name)
            for line in station_lines:
                if line not in merged:
                    merged.append(line)
            self.graph.set_station_lines(name, merged)
            for line in station_lines:
                self._register_line(line)

        for connection in data.get("connections", []):
            try:
                source_name = connection["source"]
                dest_name = connection["dest"]
                distance = int(connection["distance"])
                line = connection.get("line", "")
            except (KeyError, TypeError, ValueError):
                self.skipped_connections.append(connection)
                continue
            source = self.name_to_number.get(source_name)
            dest = self.name_to_number.get(dest_name)
            if source is None or dest is None or distance < 0:
                self.skipped_connections.append(connection)
                continue
            self.graph.add_edge(Edge(source, dest, distance, line))
            self._register_line(line)

    # ------------------------------------------------------------------ queries
    def number_of(self, station_name: str):
        """Return the station number for an official station name, or None."""
        return self.name_to_number.get(station_name)

    def name_of(self, number: str):
        """Return the official station name for a station number, or None."""
        return self.number_to_name.get(number)

    def station_names(self) -> list[str]:
        """Return all official station names sorted alphabetically."""
        return sorted(self.name_to_number.keys())

    def stations_on_line(self, line: str) -> list[str]:
        """Return the names of stations served by the given line."""
        return [name for name in self.station_names() if line in self.graph.lines_of(name)]

    def transfer_stations(self) -> list[str]:
        """Return names of stations served by more than one line."""
        return [name for name in self.station_names() if len(self.graph.lines_of(name)) > 1]

    def find_station(self, query: str):
        """Resolve a user-supplied station name.

        Returns:
            ``(official_name, exact)`` where ``exact`` is True when the name
            matches an official station name after normalization, or False when
            the nearest station name was chosen by fuzzy matching. Returns None
            when no reasonable match exists.
        """
        if query is None:
            return None
        if query in self.name_to_number:
            return query, True
        key = self.normalize(query)
        if not key:
            return None
        if key in self._normalized_names:
            return self._normalized_names[key], True
        close = difflib.get_close_matches(key, list(self._normalized_names.keys()), n=1, cutoff=0.6)
        if close:
            return self._normalized_names[close[0]], False
        return None
