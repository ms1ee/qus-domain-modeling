"""Subway network model.

Builds the weighted graph from the subway dataset (``subway_data.json`` content)
and provides station/line lookups and data update operations. Station numbers
are assigned here (the ``Graph`` itself never assigns them).
"""

import copy
import math

from data_loader import DATA_FILE_PATH, load_subway_data
from models import Edge, Graph


class SubwayNetworkError(Exception):
    """Raised when a network lookup or update fails."""


class StationNotFoundError(SubwayNetworkError):
    """Raised when a station name cannot be resolved to a known station."""

    def __init__(self, name):
        super().__init__(f"Station '{name}' does not exist")
        self.station_name = name


def clean_text(value):
    """Convert a value to a stripped string ('' for None)."""
    if value is None:
        return ""
    return str(value).strip()


def is_valid_distance(value):
    """Return True if ``value`` is a finite, positive number (meters)."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    return math.isfinite(value) and value > 0


class SubwayNetwork:
    """The Beijing Subway network as a weighted undirected graph.

    Attributes:
        station_to_number: dict mapping official station names to station numbers.
        number_to_station: dict mapping station numbers to station names.
        graph: ``Graph`` instance whose vertices are station numbers.
        lines: dict mapping line names to sorted lists of station numbers.
        invalid_connections: list of ``(index, reason)`` for skipped connections.
    """

    def __init__(self, data):
        if not isinstance(data, dict):
            raise SubwayNetworkError("Network data must be a dictionary")
        self._data = {
            "stations": copy.deepcopy(data.get("stations", [])),
            "connections": copy.deepcopy(data.get("connections", [])),
        }
        self.station_to_number = {}
        self.number_to_station = {}
        self.graph = Graph()
        self.lines = {}
        self.invalid_connections = []
        self._build()

    @classmethod
    def from_file(cls, path=DATA_FILE_PATH):
        """Create a network from a subway dataset JSON file."""
        return cls(load_subway_data(path))

    @property
    def data(self):
        """A deep copy of the raw dataset (stations and connections)."""
        return copy.deepcopy(self._data)

    # ----- construction ------------------------------------------------------
    def _build(self):
        """(Re)build the graph and lookup tables from the raw dataset."""
        names = []
        station_lines = {}
        for entry in self._data["stations"]:
            if not isinstance(entry, dict):
                continue
            name = clean_text(entry.get("name"))
            if not name:
                continue
            if name not in station_lines:
                names.append(name)
                station_lines[name] = []
            for line in entry.get("lines", []) or []:
                line_name = clean_text(line)
                if line_name and line_name not in station_lines[name]:
                    station_lines[name].append(line_name)

        self.station_to_number = {}
        self.number_to_station = {}
        self.graph = Graph()
        for number, name in enumerate(names):
            self.station_to_number[name] = number
            self.number_to_station[number] = name
            self.graph.add_vertex(number)
            self.graph.set_station_lines(name, station_lines[name])

        line_members = {}
        for name, lines in station_lines.items():
            number = self.station_to_number[name]
            for line_name in lines:
                line_members.setdefault(line_name, set()).add(number)

        self.invalid_connections = []
        for index, conn in enumerate(self._data["connections"]):
            if not isinstance(conn, dict):
                self.invalid_connections.append((index, "not an object"))
                continue
            src = clean_text(conn.get("source"))
            dst = clean_text(conn.get("dest"))
            line_name = clean_text(conn.get("line"))
            distance = conn.get("distance")
            if src not in self.station_to_number or dst not in self.station_to_number:
                self.invalid_connections.append((index, "unknown endpoint station"))
                continue
            if src == dst:
                self.invalid_connections.append((index, "self loop"))
                continue
            if not line_name:
                self.invalid_connections.append((index, "missing line"))
                continue
            if not is_valid_distance(distance):
                self.invalid_connections.append((index, "invalid distance"))
                continue
            s = self.station_to_number[src]
            d = self.station_to_number[dst]
            try:
                edge = Edge(s, d, distance, line_name)
            except ValueError:
                self.invalid_connections.append((index, "invalid edge"))
                continue
            self.graph.add_edge(edge)
            line_members.setdefault(line_name, set()).update((s, d))

        self.lines = {line_name: sorted(members) for line_name, members in line_members.items()}

    # ----- lookups -----------------------------------------------------------
    def station_names(self):
        """Return sorted official station names."""
        return sorted(self.station_to_number)

    def line_names(self):
        """Return sorted line names."""
        return sorted(self.lines)

    def lines_of_station(self, name):
        """Return the lines serving a station (empty list if unknown)."""
        return list(self.graph.station_lines.get(name, []))

    def is_transfer_station(self, name):
        """Return True if the station is served by more than one line."""
        return len(self.lines_of_station(name)) > 1

    def stations_on_line(self, line_name):
        """Return the station names served by a line, ordered by station number."""
        return [self.number_to_station[n] for n in self.lines.get(line_name, [])]

    def standardize_station(self, name):
        """Map user input to an official station name.

        Matching ignores surrounding whitespace and letter case.

        Returns:
            str or None: The official name, or None if no station matches.
        """
        cleaned = clean_text(name)
        if not cleaned:
            return None
        if cleaned in self.station_to_number:
            return cleaned
        folded = cleaned.casefold()
        for candidate in self.station_to_number:
            if candidate.casefold() == folded:
                return candidate
        return None

    def standardize_line(self, name):
        """Map user input to an official line name (case-insensitive)."""
        cleaned = clean_text(name)
        if not cleaned:
            return None
        if cleaned in self.lines:
            return cleaned
        folded = cleaned.casefold()
        for candidate in self.lines:
            if candidate.casefold() == folded:
                return candidate
        return None

    def get_station_number(self, name):
        """Return the station number for a station name.

        Raises:
            StationNotFoundError: If the station does not exist.
        """
        std = self.standardize_station(name)
        if std is None:
            raise StationNotFoundError(name)
        return self.station_to_number[std]

    def get_station_name(self, number):
        """Return the station name for a station number."""
        return self.number_to_station[number]

    # ----- data updates ------------------------------------------------------
    def _find_entries(self, name):
        return [e for e in self._data["stations"] if isinstance(e, dict) and clean_text(e.get("name")) == name]

    def add_line(self, line_name, station_names, distances):
        """Add a new line with an ordered station sequence.

        Stations that do not exist yet are created; existing stations gain the
        new line. Consecutive stations are connected with the given distances.

        Args:
            line_name: Name of the new line.
            station_names: Ordered list of station names on the line.
            distances: List of distances (meters) between consecutive stations.

        Raises:
            SubwayNetworkError: If the input is invalid.
        """
        line = clean_text(line_name)
        if not line:
            raise SubwayNetworkError("Line name must not be empty")
        if line in self.lines:
            raise SubwayNetworkError(f"Line '{line}' already exists")
        names = [clean_text(n) for n in station_names]
        if len(names) < 2:
            raise SubwayNetworkError("A line needs at least two stations")
        if any(not n for n in names):
            raise SubwayNetworkError("Station names must not be empty")
        if len(set(names)) != len(names):
            raise SubwayNetworkError("Station names on a line must be unique")
        distances = list(distances)
        if len(distances) != len(names) - 1:
            raise SubwayNetworkError("Number of distances must be one less than the number of stations")
        for value in distances:
            if not is_valid_distance(value):
                raise SubwayNetworkError(f"Invalid distance {value!r}; must be a positive number")

        for name in names:
            entries = self._find_entries(name)
            if not entries:
                self._data["stations"].append({"name": name, "lines": [line]})
            else:
                for entry in entries:
                    lines = entry.setdefault("lines", [])
                    if line not in lines:
                        lines.append(line)
        for i in range(len(names) - 1):
            self._data["connections"].append({
                "source": names[i],
                "dest": names[i + 1],
                "distance": distances[i],
                "line": line,
            })
        self._build()

    def modify_station(self, old_name, new_name=None, lines=None):
        """Rename a station and/or replace its line list.

        Args:
            old_name: Current official station name.
            new_name: New station name (optional).
            lines: New list of lines for the station (optional).

        Raises:
            StationNotFoundError: If ``old_name`` does not exist.
            SubwayNetworkError: If the new name is already used.
        """
        std = self.standardize_station(old_name)
        if std is None:
            raise StationNotFoundError(old_name)
        if new_name is not None:
            target = clean_text(new_name)
            if not target:
                raise SubwayNetworkError("New station name must not be empty")
            if target != std and target in self.station_to_number:
                raise SubwayNetworkError(f"Station '{target}' already exists")
            for entry in self._find_entries(std):
                entry["name"] = target
            for conn in self._data["connections"]:
                if isinstance(conn, dict):
                    if clean_text(conn.get("source")) == std:
                        conn["source"] = target
                    if clean_text(conn.get("dest")) == std:
                        conn["dest"] = target
            std = target
        if lines is not None:
            cleaned_lines = list(dict.fromkeys(clean_text(x) for x in lines if clean_text(x)))
            entries = self._find_entries(std)
            if not entries:
                self._data["stations"].append({"name": std, "lines": cleaned_lines})
            else:
                entries[0]["lines"] = cleaned_lines
                for extra in entries[1:]:
                    extra["lines"] = cleaned_lines
        self._build()

    def update_distance(self, source, dest, distance, line=None):
        """Update the distance of the connection(s) between two stations.

        Args:
            source: One endpoint station name.
            dest: The other endpoint station name.
            distance: New distance in meters.
            line: Optional line name to restrict the update to one line.

        Returns:
            int: Number of connections updated.

        Raises:
            StationNotFoundError: If a station does not exist.
            SubwayNetworkError: If the distance is invalid or no connection matches.
        """
        s = self.standardize_station(source)
        if s is None:
            raise StationNotFoundError(source)
        d = self.standardize_station(dest)
        if d is None:
            raise StationNotFoundError(dest)
        if not is_valid_distance(distance):
            raise SubwayNetworkError(f"Invalid distance {distance!r}; must be a positive number")
        line_name = None
        if line is not None:
            line_name = self.standardize_line(line)
            if line_name is None:
                raise SubwayNetworkError(f"Line '{line}' does not exist")

        matched = 0
        for conn in self._data["connections"]:
            if not isinstance(conn, dict):
                continue
            pair = {clean_text(conn.get("source")), clean_text(conn.get("dest"))}
            if pair != {s, d}:
                continue
            if line_name is not None and clean_text(conn.get("line")) != line_name:
                continue
            conn["distance"] = distance
            matched += 1
        if matched == 0:
            raise SubwayNetworkError(f"No connection found between '{s}' and '{d}'")
        self._build()
        return matched
