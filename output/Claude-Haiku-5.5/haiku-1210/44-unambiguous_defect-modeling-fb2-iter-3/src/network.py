"""Subway network model: station registry, line registry and graph.

``SubwayNetwork`` owns the mapping between station names and station numbers,
keeps the list of stations of every line, and holds the ``Graph`` used by the
path finder. Station numbers are assigned here (the Graph does not assign them).
"""

import re
from numbers import Real

from models import Edge, Graph


def clean_name(value, what="name"):
    """Strip a name and reject empty values."""
    if value is None:
        raise ValueError(f"{what} must not be empty")
    text = str(value).strip()
    if not text:
        raise ValueError(f"{what} must not be empty")
    return text


def normalize_station_name(name):
    """Return a comparison key for a station name.

    Whitespace is removed, a trailing '站' ("station") is dropped and the
    result is case-folded, so '北京南站' and '北京南' map to the same key.
    """
    text = "".join(str(name).split())
    if len(text) > 1 and text.endswith("站"):
        text = text[:-1]
    return text.casefold()


class SubwayNetwork:
    """The Beijing Subway network.

    Attributes:
        name: display name of the network.
        data_source: where the data was loaded from.
        graph: the weighted undirected ``Graph``.
        station_to_number: station name -> station number.
        number_to_station: station number -> station name.
        line_stations: line name -> list of station names served by the line.
    """

    def __init__(self, name="Beijing Subway", data_source=""):
        self.name = name
        self.data_source = data_source
        self.graph = Graph()
        self.station_to_number = {}
        self.number_to_station = {}
        self.line_stations = {}
        self._normalized_index = {}
        self._connection_keys = set()
        self._next_number = 0

    # ----- sizes ----------------------------------------------------------
    @property
    def station_count(self):
        return len(self.station_to_number)

    @property
    def connection_count(self):
        return self.graph.edge_count

    # ----- stations -------------------------------------------------------
    def add_station(self, name, lines=()):
        """Add a station (or merge lines into an existing one) and return its number."""
        name = clean_name(name, "Station name")
        new_lines = [clean_name(line, "Line name") for line in lines]
        if name in self.station_to_number:
            number = self.station_to_number[name]
            merged = self.graph.get_station_lines(name) + new_lines
            self._assign_lines(name, merged)
            return number

        number = self._next_number
        self._next_number += 1
        self.station_to_number[name] = number
        self.number_to_station[number] = name
        self._normalized_index.setdefault(normalize_station_name(name), name)
        self.graph.add_vertex(number)
        self._assign_lines(name, new_lines)
        return number

    def _assign_lines(self, name, lines):
        unique = list(dict.fromkeys(lines))
        self.graph.set_station_lines(name, unique)
        for line in unique:
            members = self.line_stations.setdefault(line, [])
            if name not in members:
                members.append(name)

    def has_station(self, name):
        """Return True if the name (after standardization) is a known station."""
        return self.standardize_station_name(name) is not None

    def standardize_station_name(self, name):
        """Map a user-supplied name to the official station name, or None."""
        if name is None:
            return None
        text = str(name).strip()
        if not text:
            return None
        if text in self.station_to_number:
            return text
        key = normalize_station_name(text)
        if not key:
            return None
        return self._normalized_index.get(key)

    def get_station_number(self, name):
        """Return the station number of a (standardized) station name."""
        canonical = self.standardize_station_name(name)
        if canonical is None:
            raise KeyError(f"Unknown station '{name}'")
        return self.station_to_number[canonical]

    def get_station_name(self, number):
        """Return the official name of a station number."""
        return self.number_to_station[number]

    def get_station_lines(self, name):
        """Return the lines serving a station."""
        canonical = self.standardize_station_name(name)
        if canonical is None:
            raise KeyError(f"Unknown station '{name}'")
        return self.graph.get_station_lines(canonical)

    def is_transfer_station(self, name):
        """Return True if the station is served by more than one line."""
        return len(self.get_station_lines(name)) > 1

    def station_names(self):
        """Return all official station names, sorted."""
        return sorted(self.station_to_number)

    def modify_station(self, station_name, new_name=None, lines=None):
        """Rename a station and/or replace its line list.

        Returns:
            The (possibly new) official name of the station.
        """
        current = self.get_station_name(self.get_station_number(station_name))
        number = self.station_to_number[current]
        target = current

        if new_name is not None:
            new_name = clean_name(new_name, "Station name")
            if new_name != current:
                if new_name in self.station_to_number:
                    raise ValueError(f"Station '{new_name}' already exists")
                old_lines = self.graph.get_station_lines(current)
                del self.station_to_number[current]
                self.station_to_number[new_name] = number
                self.number_to_station[number] = new_name
                self.graph.station_lines.pop(current, None)
                self.graph.set_station_lines(new_name, old_lines)
                for line in old_lines:
                    members = self.line_stations.get(line, [])
                    self.line_stations[line] = [new_name if m == current else m for m in members]
                old_key = normalize_station_name(current)
                if self._normalized_index.get(old_key) == current:
                    del self._normalized_index[old_key]
                self._normalized_index.setdefault(normalize_station_name(new_name), new_name)
                target = new_name

        if lines is not None:
            new_lines = list(dict.fromkeys(clean_name(line, "Line name") for line in lines))
            for line in self.graph.get_station_lines(target):
                if line not in new_lines:
                    self.line_stations[line] = [m for m in self.line_stations.get(line, []) if m != target]
            self.graph.set_station_lines(target, new_lines)
            for line in new_lines:
                members = self.line_stations.setdefault(line, [])
                if target not in members:
                    members.append(target)
        return target

    # ----- lines ----------------------------------------------------------
    def find_line(self, name):
        """Return the canonical line name matching ``name``, or None.

        Accepts case-insensitive names ("line 1") and short forms ("1", "1号线").
        """
        if name is None:
            return None
        text = str(name).strip()
        if not text:
            return None
        if text in self.line_stations:
            return text
        key = text.casefold()
        for line in self.line_stations:
            if line.casefold() == key:
                return line
        match = re.fullmatch(r"(?i)(?:line\s*)?(\d+)(?:号线)?", text)
        if match:
            candidate = f"Line {match.group(1)}"
            if candidate in self.line_stations:
                return candidate
        return None

    def line_names(self):
        """Return all line names, sorted."""
        return sorted(self.line_stations)

    def stations_of_line(self, line):
        """Return the station names served by a line."""
        canonical = self.find_line(line)
        if canonical is None:
            raise KeyError(f"Unknown line '{line}'")
        return list(self.line_stations[canonical])

    def add_line(self, line_name, station_names, distances):
        """Add a brand new line made of consecutive stations.

        Args:
            line_name: name of the new line (must not exist yet).
            station_names: ordered list of station names (existing stations are reused).
            distances: distances in meters between consecutive stations.
        """
        line = clean_name(line_name, "Line name")
        if line in self.line_stations:
            raise ValueError(f"Line '{line}' already exists")
        names = [clean_name(n, "Station name") for n in station_names]
        if len(names) < 2:
            raise ValueError("A line needs at least two stations")
        if len(distances) != len(names) - 1:
            raise ValueError("Number of distances must be one less than number of stations")
        names = [self.standardize_station_name(n) or n for n in names]
        for i in range(len(names) - 1):
            self.add_connection(names[i], names[i + 1], distances[i], line)
        return names

    # ----- connections ----------------------------------------------------
    def add_connection(self, source_name, dest_name, distance, line):
        """Add an undirected connection between two stations on a line.

        Missing stations are created automatically. Duplicate connections
        (same pair of stations on the same line) are ignored.

        Returns:
            True if a new edge was added, False if it already existed.
        """
        source_name = clean_name(source_name, "Station name")
        dest_name = clean_name(dest_name, "Station name")
        line = clean_name(line, "Line name")
        if source_name == dest_name:
            raise ValueError("A connection must join two different stations")
        if not isinstance(distance, Real) or isinstance(distance, bool) or distance < 0:
            raise ValueError(f"Invalid distance {distance!r} for connection {source_name}-{dest_name}")

        src = self.add_station(source_name, [line])
        dst = self.add_station(dest_name, [line])
        key = (min(src, dst), max(src, dst), line)
        if key in self._connection_keys:
            return False
        self._connection_keys.add(key)
        self.graph.add_edge(Edge(src, dst, distance, line))
        return True

    def update_distance(self, station_a, station_b, distance, line=None):
        """Update the distance between two directly connected stations.

        Returns:
            The number of edges updated. Raises KeyError if no such connection exists.
        """
        number_a = self.get_station_number(station_a)
        number_b = self.get_station_number(station_b)
        count = self.graph.update_edge_distance(number_a, number_b, distance, line)
        if count == 0:
            raise KeyError(f"No connection between '{station_a}' and '{station_b}'")
        return count
