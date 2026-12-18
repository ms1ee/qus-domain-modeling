"""Subway network model: station registry, line registry and graph construction.

This module maps official station names to integer station numbers, builds the
``Graph`` from the dataset, performs fuzzy station-name resolution, and offers
data update operations (adding lines, modifying stations, updating distances).
"""

import difflib

from models import Edge, Graph


class StationNotFoundError(Exception):
    """Raised when a station name cannot be resolved to a known station."""

    def __init__(self, name):
        super().__init__(f"station '{name}' not found")
        self.name = name


def normalize_name(name):
    """Normalize a station name for lookup: drop whitespace, lowercase, drop trailing '站'."""
    return "".join(str(name).split()).lower().rstrip("站")


class SubwayNetwork:
    """In-memory model of the subway network.

    Attributes:
        graph: The weighted directed ``Graph`` (vertices are station numbers).
        station_to_number: dict official station name -> station number.
        number_to_station: dict station number -> official station name.
        line_stations: dict line name -> list of station names on that line.
        connections: list of connection records (dicts with source, dest,
            distance, line) mirroring the dataset.
    """

    def __init__(self, data):
        self.graph = Graph()
        self.station_to_number = {}
        self.number_to_station = {}
        self.line_stations = {}
        self.connections = []
        self._next_number = 0
        self._name_index = {}
        self._build(data)

    # ------------------------------------------------------------------
    # Construction
    # ------------------------------------------------------------------
    def _build(self, data):
        for station in data.get("stations", []):
            self._register_station(station["name"], station.get("lines", []))
        for conn in data.get("connections", []):
            self._add_connection_record(
                conn["source"], conn["dest"], int(conn["distance"]), conn["line"]
            )
        self._refresh_index()

    def _register_station(self, name, lines=()):
        """Assign a number to ``name`` if needed and merge in ``lines``."""
        if name not in self.station_to_number:
            number = self._next_number
            self._next_number += 1
            self.station_to_number[name] = number
            self.number_to_station[number] = name
            self.graph.add_vertex(number)
            self.graph.set_station_lines(name, [])
        known = self.graph.station_lines[name]
        for line in lines:
            if line not in known:
                known.append(line)
        return self.station_to_number[name]

    def _add_connection_record(self, source, dest, distance, line):
        """Add one directed connection and keep all registries consistent."""
        src = self._register_station(source, [line])
        dst = self._register_station(dest, [line])
        self.graph.add_edge(Edge(src, dst, distance, line))
        self.connections.append(
            {"source": source, "dest": dest, "distance": distance, "line": line}
        )
        stations = self.line_stations.setdefault(line, [])
        for name in (source, dest):
            if name not in stations:
                stations.append(name)

    def _refresh_index(self):
        """Rebuild the normalized-name index used for fuzzy lookup."""
        self._name_index = {}
        for name in self.station_to_number:
            self._name_index.setdefault(normalize_name(name), name)

    @staticmethod
    def _validate_distance(distance):
        if isinstance(distance, bool) or not isinstance(distance, int) or distance <= 0:
            raise ValueError("distance must be a positive integer number of meters")

    # ------------------------------------------------------------------
    # Queries
    # ------------------------------------------------------------------
    def station_names(self):
        """Return all official station names, sorted."""
        return sorted(self.station_to_number)

    def has_station(self, name):
        """Return True if ``name`` is an official station name."""
        return name in self.station_to_number

    def number_of(self, name):
        """Return the station number for an official station name."""
        try:
            return self.station_to_number[name]
        except KeyError:
            raise StationNotFoundError(name) from None

    def name_of(self, number):
        """Return the official station name for a station number."""
        return self.number_to_station[number]

    def lines_of(self, name):
        """Return the list of lines serving a station."""
        if name not in self.station_to_number:
            raise StationNotFoundError(name)
        return list(self.graph.station_lines[name])

    def is_transfer_station(self, name):
        """Return True if the station is served by more than one line."""
        return len(self.lines_of(name)) > 1

    def line_names(self):
        """Return all line names, sorted."""
        return sorted(self.line_stations)

    def stations_on_line(self, line):
        """Return the station names served by ``line``."""
        return list(self.line_stations.get(line, []))

    def resolve_station(self, query):
        """Resolve a user-typed station name to an official name.

        Returns:
            tuple (official_name, exact): ``exact`` is False when the name was
            matched to the nearest station by fuzzy matching.

        Raises:
            StationNotFoundError: If no station is a reasonable match.
        """
        text = str(query).strip()
        if not text:
            raise StationNotFoundError(query)
        if text in self.station_to_number:
            return text, True
        key = normalize_name(text)
        if key in self._name_index:
            return self._name_index[key], True
        matches = difflib.get_close_matches(key, list(self._name_index), n=1, cutoff=0.6)
        if matches:
            return self._name_index[matches[0]], False
        raise StationNotFoundError(text)

    # ------------------------------------------------------------------
    # Data updates
    # ------------------------------------------------------------------
    def add_connection(self, source, dest, distance, line):
        """Add a single directed connection between two stations.

        Stations that do not exist yet are created.
        """
        self._validate_distance(distance)
        if source == dest:
            raise ValueError("a connection must join two different stations")
        if not line:
            raise ValueError("a connection must name its line")
        self._add_connection_record(source, dest, int(distance), line)
        self._refresh_index()

    def add_line(self, line_name, station_names, distances):
        """Add a new line as a sequence of stations.

        Consecutive stations are connected in both directions, since a subway
        line is operated in both directions.

        Args:
            line_name: Name of the new line.
            station_names: Ordered list of station names (at least two).
            distances: Distances in meters between consecutive stations.

        Raises:
            ValueError: On duplicate lines, invalid lengths or distances.
        """
        if not line_name:
            raise ValueError("line name must not be empty")
        if line_name in self.line_stations:
            raise ValueError(f"line '{line_name}' already exists")
        if len(station_names) < 2:
            raise ValueError("a line needs at least two stations")
        if len(set(station_names)) != len(station_names):
            raise ValueError("a line cannot list the same station twice")
        if len(distances) != len(station_names) - 1:
            raise ValueError("one distance is required between each pair of consecutive stations")
        for distance in distances:
            self._validate_distance(distance)
        for i, distance in enumerate(distances):
            first, second = station_names[i], station_names[i + 1]
            self._add_connection_record(first, second, int(distance), line_name)
            self._add_connection_record(second, first, int(distance), line_name)
        self._refresh_index()

    def modify_station(self, old_name, new_name=None, add_lines=(), remove_lines=()):
        """Rename a station and/or change its line affiliations.

        Returns:
            str: The (possibly new) official name of the station.
        """
        if old_name not in self.station_to_number:
            raise StationNotFoundError(old_name)
        target = (new_name or old_name).strip()
        if not target:
            raise ValueError("station name must not be empty")
        if target != old_name and target in self.station_to_number:
            raise ValueError(f"station '{target}' already exists")

        number = self.station_to_number[old_name]
        lines = self.graph.station_lines.pop(old_name)
        for line in add_lines:
            if line not in lines:
                lines.append(line)
        for line in remove_lines:
            if line in lines:
                lines.remove(line)

        if target != old_name:
            del self.station_to_number[old_name]
            self.station_to_number[target] = number
            self.number_to_station[number] = target
            for conn in self.connections:
                if conn["source"] == old_name:
                    conn["source"] = target
                if conn["dest"] == old_name:
                    conn["dest"] = target
            for stations in self.line_stations.values():
                for index, name in enumerate(stations):
                    if name == old_name:
                        stations[index] = target
        self.graph.station_lines[target] = lines
        self._refresh_index()
        return target

    def update_distance(self, source, dest, distance, line=None):
        """Update the distance of the connection(s) from ``source`` to ``dest``.

        Returns:
            int: Number of connections updated.

        Raises:
            ValueError: If no matching connection exists.
        """
        self._validate_distance(distance)
        src = self.number_of(source)
        dst = self.number_of(dest)
        edges = self.graph.find_edges(src, dst, line)
        if not edges:
            raise ValueError(f"no connection from '{source}' to '{dest}'")
        for edge in edges:
            edge.distance = int(distance)
        for conn in self.connections:
            if conn["source"] == source and conn["dest"] == dest and (line is None or conn["line"] == line):
                conn["distance"] = int(distance)
        return len(edges)
