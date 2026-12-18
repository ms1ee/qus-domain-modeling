"""Subway network model: station registry, graph construction and data updates."""

import math
import re
import unicodedata

from models import Edge, Graph, normalize_line_name

_NAME_SUFFIXES = ("station", "站")


class UnknownStationError(ValueError):
    """Raised when a station name cannot be matched to a station of the network."""

    def __init__(self, name):
        super().__init__(f"station {name!r} does not exist")
        self.name = name


def _clean_text(value):
    """Strip surrounding whitespace from a value and return it as str."""
    return str(value).strip()


def normalize_name(name):
    """Return a lookup key for a station name.

    The key ignores Unicode width differences, case, whitespace and the
    trailing "站" / "station" suffix, so "西单", "西单站" and "Xidan" variants
    of the same spelling resolve consistently.
    """
    text = unicodedata.normalize("NFKC", str(name)).strip()
    text = re.sub(r"\s+", "", text).lower()
    for suffix in _NAME_SUFFIXES:
        if text.endswith(suffix) and len(text) > len(suffix):
            text = text[: -len(suffix)]
    return text


def validate_distance(distance):
    """Validate a distance in meters and return it as a positive int.

    Raises:
        ValueError: if the value is not a finite positive number.
    """
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise ValueError(f"distance must be a number of meters, got {distance!r}")
    if math.isnan(distance) or math.isinf(distance):
        raise ValueError(f"distance must be finite, got {distance!r}")
    meters = int(round(distance))
    if meters <= 0:
        raise ValueError(f"distance must be positive, got {distance!r}")
    return meters


class SubwayNetwork:
    """Holds the station registry and the weighted undirected subway graph.

    Attributes:
        graph: the Graph instance (station numbers are vertices).
        station_to_number: dict official station name -> station number.
        number_to_station: dict station number -> official station name.
        load_warnings: list of messages about data entries that were skipped.
    """

    def __init__(self):
        self.graph = Graph()
        self.station_to_number = {}
        self.number_to_station = {}
        self.load_warnings = []
        self._name_index = {}      # normalized name -> official name
        self._line_names = []      # registered line names, in order of appearance
        self._next_number = 0

    # ------------------------------------------------------------------ build
    @classmethod
    def from_data(cls, data):
        """Build a network from the dict returned by load_subway_data()."""
        network = cls()
        for station in data.get("stations", []):
            try:
                network.add_station(station["name"], station.get("lines", []))
            except (KeyError, TypeError, ValueError) as exc:
                network.load_warnings.append(f"skipped station {station!r}: {exc}")
        for conn in data.get("connections", []):
            try:
                network.add_connection(conn["source"], conn["dest"], conn["distance"], conn["line"])
            except (KeyError, TypeError, ValueError) as exc:
                network.load_warnings.append(f"skipped connection {conn!r}: {exc}")
        return network

    def add_station(self, name, lines=()):
        """Register a station (or merge lines into an existing one). Returns its number."""
        official = _clean_text(name)
        if not official:
            raise ValueError("station name must not be empty")
        if official in self.station_to_number:
            number = self.station_to_number[official]
        else:
            key = normalize_name(official)
            if key in self._name_index:
                raise ValueError(
                    f"station name {official!r} conflicts with existing station "
                    f"{self._name_index[key]!r}"
                )
            number = self._next_number
            self._next_number += 1
            self.station_to_number[official] = number
            self.number_to_station[number] = official
            self._name_index[key] = official
            self.graph.add_vertex(number)
            self.graph.set_station_lines(official, [])
        for line in lines:
            self._attach_line(official, line)
        return number

    def add_connection(self, source, dest, distance, line):
        """Add a direct connection between two stations on a line. Returns the Edge.

        Unknown stations are created automatically and attached to ``line``.
        """
        line_name = _clean_text(line)
        if not line_name:
            raise ValueError("line must not be empty")
        meters = validate_distance(distance)
        src_name = self._ensure_station(source, line_name)
        dst_name = self._ensure_station(dest, line_name)
        if src_name == dst_name:
            raise ValueError("connection endpoints must be different stations")
        line_name = self._register_line(line_name)
        src = self.station_to_number[src_name]
        dst = self.station_to_number[dst_name]
        if self.find_edge(src, dst, line_name) is not None:
            raise ValueError(f"connection {src_name} - {dst_name} on {line_name} already exists")
        edge = Edge(src, dst, meters, line_name)
        self.graph.add_edge(edge)
        return edge

    # ----------------------------------------------------------- lookup
    def resolve_station(self, name):
        """Map user input to the official station name.

        Raises:
            UnknownStationError: if no station matches.
        """
        if name is None:
            raise UnknownStationError(name)
        text = _clean_text(name)
        if text in self.station_to_number:
            return text
        key = normalize_name(text)
        if key and key in self._name_index:
            return self._name_index[key]
        raise UnknownStationError(text)

    def has_station(self, name):
        """Return True if the name resolves to a station."""
        try:
            self.resolve_station(name)
        except UnknownStationError:
            return False
        return True

    def station_number(self, name):
        """Return the station number for a (possibly non-standard) station name."""
        return self.station_to_number[self.resolve_station(name)]

    def find_station_name(self, number):
        """Return the official name of a station number."""
        return self.number_to_station[number]

    def find_edge(self, u, v, line=None):
        """Return an existing edge between station numbers u and v (optionally on a line)."""
        for edge in self.graph.adj(u):
            if edge.other(u) == v and (line is None or edge.line == line):
                return edge
        return None

    def find_line(self, name):
        """Return the registered line name matching ``name``, or None."""
        key = normalize_line_name(name)
        for line in self._line_names:
            if normalize_line_name(line) == key:
                return line
        return None

    def line_names(self):
        """Return the list of all registered line names."""
        return list(self._line_names)

    def stations(self):
        """Return the list of official station names."""
        return list(self.station_to_number.keys())

    def get_station_lines(self, name):
        """Return the lines serving a station."""
        return list(self.graph.station_lines[self.resolve_station(name)])

    def transfer_stations(self):
        """Return sorted names of stations served by two or more lines."""
        return sorted(
            name for name, lines in self.graph.station_lines.items() if len(lines) >= 2
        )

    def line_stations(self, line):
        """Return the station names of a line in travel order (best effort)."""
        canonical = self._canonical_line(line)
        adjacency = {}
        for edge in self.graph.edges():
            if edge.line != canonical:
                continue
            adjacency.setdefault(edge.source, []).append(edge.dest)
            adjacency.setdefault(edge.dest, []).append(edge.source)
        if not adjacency:
            return []
        ends = sorted(node for node, nbrs in adjacency.items() if len(nbrs) == 1)
        start = ends[0] if ends else min(adjacency)
        order = [start]
        visited = {start}
        current = start
        while True:
            nxt = [node for node in adjacency[current] if node not in visited]
            if not nxt:
                break
            current = nxt[0]
            visited.add(current)
            order.append(current)
        for node in sorted(adjacency):
            if node not in visited:
                order.append(node)
        return [self.number_to_station[node] for node in order]

    # ----------------------------------------------------------- updates
    def add_line(self, line_name, station_names, distances):
        """Add a new line through the given ordered stations.

        Args:
            line_name: name of the new line, e.g. "Line 99".
            station_names: ordered list of station names (new names are created).
            distances: list of meter distances between consecutive stations.

        Returns:
            The registered line name.
        """
        line = _clean_text(line_name)
        if not line:
            raise ValueError("line name must not be empty")
        if self.find_line(line) is not None:
            raise ValueError(f"line {line!r} already exists")
        names = [_clean_text(name) for name in station_names]
        if len(names) < 2:
            raise ValueError("a line needs at least two stations")
        if len(distances) != len(names) - 1:
            raise ValueError("expected one distance per pair of adjacent stations")
        meters = [validate_distance(d) for d in distances]
        for a, b in zip(names, names[1:]):
            if a == b:
                raise ValueError("adjacent stations on a line must be different")
        for a, b, d in zip(names, names[1:], meters):
            self.add_connection(a, b, d, line)
        return self._register_line(line)

    def modify_station(self, name, new_name=None, lines=None):
        """Rename a station and/or replace the lines serving it. Returns the new name."""
        official = self.resolve_station(name)
        target = official
        if new_name is not None:
            candidate = _clean_text(new_name)
            if not candidate:
                raise ValueError("new station name must not be empty")
            if candidate != official:
                owner = self._name_index.get(normalize_name(candidate))
                if owner is not None and owner != official:
                    raise ValueError(f"station name {candidate!r} is already in use")
                self._rename(official, candidate)
                target = candidate
        if lines is not None:
            cleaned = [_clean_text(line) for line in lines if _clean_text(line)]
            if not cleaned:
                raise ValueError("a station must keep at least one line")
            self.graph.set_station_lines(target, [])
            for line in cleaned:
                self._attach_line(target, line)
        return target

    def update_distance(self, source, dest, distance, line=None):
        """Update the distance of the connection(s) between two stations.

        Returns:
            number of connections updated.
        """
        meters = validate_distance(distance)
        src = self.station_number(source)
        dst = self.station_number(dest)
        canonical = self._canonical_line(line) if line is not None else None
        matched = [
            edge for edge in self.graph.adj(src)
            if edge.other(src) == dst and (canonical is None or edge.line == canonical)
        ]
        if not matched:
            raise ValueError(f"no connection between {source!r} and {dest!r}")
        for edge in matched:
            edge.distance = meters
        return len(matched)

    # ----------------------------------------------------------- internals
    def _ensure_station(self, name, line):
        """Return the official name of a station, creating it if necessary."""
        try:
            official = self.resolve_station(name)
        except UnknownStationError:
            number = self.add_station(name, [line])
            return self.number_to_station[number]
        self._attach_line(official, line)
        return official

    def _attach_line(self, station, line):
        """Record that a station is served by a line."""
        line = _clean_text(line)
        if not line:
            return
        registered = self._register_line(line)
        station_lines = self.graph.station_lines[station]
        if registered not in station_lines:
            station_lines.append(registered)

    def _register_line(self, line):
        """Register a line name (reusing an existing spelling) and return its canonical name."""
        existing = self.find_line(line)
        if existing is not None:
            return existing
        self._line_names.append(_clean_text(line))
        return self._line_names[-1]

    def _canonical_line(self, line):
        found = self.find_line(line)
        if found is None:
            raise ValueError(f"unknown line {line!r}")
        return found

    def _rename(self, old, new):
        """Rename a station in all registries."""
        number = self.station_to_number.pop(old)
        self.station_to_number[new] = number
        self.number_to_station[number] = new
        del self._name_index[normalize_name(old)]
        self._name_index[normalize_name(new)] = new
        self.graph.station_lines[new] = self.graph.station_lines.pop(old)
