"""Subway network model: stations, lines, connections and graph.

``SubwayNetwork`` owns the station-number mapping (``station_to_number``),
the directed weighted ``Graph``, the per-line station lists, and the
name-based lookups used by the CLI.
"""

import difflib

from data_loader import load_subway_data
from models import Edge, Graph

FUZZY_MATCH_CUTOFF = 0.5


class SubwayNetworkError(Exception):
    """Base class for subway network errors."""


class StationNotFoundError(SubwayNetworkError):
    """Raised when a station name cannot be resolved."""


class PathNotFoundError(SubwayNetworkError):
    """Raised when no path exists between two stations."""


def normalize_name(name):
    """Normalise a station name for matching.

    Removes whitespace, lower-cases ASCII letters, and strips a trailing
    Chinese ``站`` (station) suffix.
    """
    text = "".join(str(name).split()).lower()
    if text.endswith("站"):
        text = text[:-1]
    return text


class SubwayNetwork:
    """Subway network built from the dataset dictionary.

    Attributes:
        graph: The weighted directed ``Graph``.
        station_to_number: Station name -> station number.
        number_to_station: Station number -> station name.
        station_lines: Station name -> list of line names.
        lines: Line name -> ordered list of station names on that line.
        connections: List of connection dicts (source, dest, distance, line).
        undeclared_stations: Station names referenced by connections but not
            declared in the station list (data integrity issue).
    """

    def __init__(self, data=None):
        if data is None:
            data = load_subway_data()
        self.graph = Graph()
        self.station_to_number = {}
        self.number_to_station = {}
        self.station_lines = {}
        self.lines = {}
        self.connections = []
        self.undeclared_stations = set()
        self._declared = set()
        self._normalized = {}
        self._next_number = 0
        self._load(data)

    # ------------------------------------------------------------------
    # Construction helpers
    # ------------------------------------------------------------------
    def _load(self, data):
        """Populate the network from the dataset dictionary."""
        for item in data.get("stations", []):
            name = str(item["name"]).strip()
            self._declared.add(name)
            self._add_station(name, item.get("lines", []))
        for conn in data.get("connections", []):
            self._add_connection(str(conn["source"]).strip(),
                                 str(conn["dest"]).strip(),
                                 int(conn["distance"]),
                                 str(conn["line"]).strip())

    def _add_station(self, name, lines=()):
        """Create a station if needed, merge line names, and return its number."""
        if name not in self.station_to_number:
            number = self._next_number
            self._next_number += 1
            self.station_to_number[name] = number
            self.number_to_station[number] = name
            self.station_lines[name] = []
            self.graph.add_vertex(number)
            self._normalized[normalize_name(name)] = name
        for line in lines:
            if line not in self.station_lines[name]:
                self.station_lines[name].append(line)
        self.graph.set_station_lines(name, self.station_lines[name])
        return self.station_to_number[name]

    def _register_line_station(self, line, station):
        """Record that ``station`` is part of ``line`` (ordered, unique)."""
        stations = self.lines.setdefault(line, [])
        if station not in stations:
            stations.append(station)

    def _add_connection(self, source, dest, distance, line):
        """Add one directed connection and its bookkeeping."""
        for name in (source, dest):
            if name not in self._declared:
                self.undeclared_stations.add(name)
        s = self._add_station(source)
        d = self._add_station(dest)
        self.graph.add_edge(Edge(s, d, distance, line))
        self.connections.append({"source": source, "dest": dest,
                                 "distance": distance, "line": line})
        self._register_line_station(line, source)
        self._register_line_station(line, dest)

    def _add_station_line(self, name, line):
        """Associate a line with an existing station."""
        if line not in self.station_lines[name]:
            self.station_lines[name].append(line)
        self.graph.set_station_lines(name, self.station_lines[name])

    # ------------------------------------------------------------------
    # Queries
    # ------------------------------------------------------------------
    @property
    def station_count(self):
        """Number of stations in the network."""
        return len(self.station_to_number)

    @property
    def connection_count(self):
        """Number of directed connections in the network."""
        return len(self.connections)

    def has_station(self, name):
        """Return True if the exact station name exists."""
        return name in self.station_to_number

    def station_names(self):
        """Return all station names in numbering order."""
        return [self.number_to_station[n] for n in sorted(self.number_to_station)]

    def line_stations(self, line):
        """Return a copy of the ordered station list of a line."""
        return list(self.lines.get(line, []))

    def line_names(self):
        """Return all line names known to the network."""
        return list(self.lines.keys())

    def resolve_station(self, name, role="Station"):
        """Resolve user input to an official station name.

        Matching order: exact name, normalised name, then the nearest name
        by similarity (accepted if the similarity is at least
        ``FUZZY_MATCH_CUTOFF``).

        Args:
            name: Raw user input.
            role: Label used in error messages, e.g. "Starting station".

        Returns:
            tuple: ``(official_name, fuzzy_matched)``.

        Raises:
            StationNotFoundError: If no reasonable match exists.
        """
        raw = "" if name is None else str(name).strip()
        if not raw:
            raise StationNotFoundError(f"{role} name is empty, please enter a station name")
        if raw in self.station_to_number:
            return raw, False
        key = normalize_name(raw)
        if key in self._normalized:
            return self._normalized[key], False
        matches = difflib.get_close_matches(key, list(self._normalized.keys()),
                                            n=1, cutoff=FUZZY_MATCH_CUTOFF)
        if matches:
            return self._normalized[matches[0]], True
        raise StationNotFoundError(f"{role} '{raw}' does not exist, please check the station name")

    # ------------------------------------------------------------------
    # Data update mechanisms
    # ------------------------------------------------------------------
    def add_line(self, line_name, station_names, distances, bidirectional=True):
        """Add a new line with its ordered stations and segment distances.

        Stations that do not yet exist are created. Connections are added
        in both directions unless ``bidirectional`` is False.

        Args:
            line_name: Name of the new line (must not already exist).
            station_names: Ordered list of station names on the line.
            distances: Distances in meters between consecutive stations.
            bidirectional: Whether to add reverse connections too.

        Returns:
            int: Number of directed connections added.

        Raises:
            ValueError: On duplicate line, invalid stations or distances.
        """
        line_name = str(line_name).strip()
        if not line_name:
            raise ValueError("line name must not be empty")
        if line_name in self.lines:
            raise ValueError(f"Line '{line_name}' already exists")
        names = [str(n).strip() for n in station_names]
        if len(names) < 2:
            raise ValueError("a line needs at least two stations")
        if len(distances) != len(names) - 1:
            raise ValueError("number of distances must be one less than number of stations")
        for d in distances:
            if isinstance(d, bool) or not isinstance(d, int) or d <= 0:
                raise ValueError("distances must be positive integers (meters)")

        for name in names:
            self._declared.add(name)
            self._add_station(name)
            self._add_station_line(name, line_name)
            self._register_line_station(line_name, name)

        added = 0
        for i, distance in enumerate(distances):
            self._add_connection(names[i], names[i + 1], distance, line_name)
            added += 1
            if bidirectional:
                self._add_connection(names[i + 1], names[i], distance, line_name)
                added += 1
        return added

    def modify_station(self, old_name, new_name=None, lines=None):
        """Rename a station and/or replace its line list.

        Args:
            old_name: Existing official station name.
            new_name: New name (optional).
            lines: New list of line names (optional).

        Returns:
            str: The station's name after modification.

        Raises:
            StationNotFoundError: If ``old_name`` does not exist.
            ValueError: If ``new_name`` is empty or already taken.
        """
        if old_name not in self.station_to_number:
            raise StationNotFoundError(f"Station '{old_name}' does not exist")
        name = old_name
        if new_name is not None:
            new_name = str(new_name).strip()
            if not new_name:
                raise ValueError("new station name must not be empty")
            if new_name != old_name:
                if new_name in self.station_to_number:
                    raise ValueError(f"Station '{new_name}' already exists")
                number = self.station_to_number.pop(old_name)
                self.station_to_number[new_name] = number
                self.number_to_station[number] = new_name
                self.station_lines[new_name] = self.station_lines.pop(old_name)
                self.graph.station_lines.pop(old_name, None)
                self._declared.discard(old_name)
                self._declared.add(new_name)
                if old_name in self.undeclared_stations:
                    self.undeclared_stations.discard(old_name)
                    self.undeclared_stations.add(new_name)
                for stations in self.lines.values():
                    for i, st in enumerate(stations):
                        if st == old_name:
                            stations[i] = new_name
                for conn in self.connections:
                    if conn["source"] == old_name:
                        conn["source"] = new_name
                    if conn["dest"] == old_name:
                        conn["dest"] = new_name
                self._normalized = {normalize_name(n): n for n in self.station_to_number}
                name = new_name
        if lines is not None:
            self.station_lines[name] = list(dict.fromkeys(lines))
        self.graph.set_station_lines(name, self.station_lines[name])
        return name

    def update_distance(self, source, dest, distance):
        """Update the distance between two adjacent stations (both directions).

        Args:
            source: Official name of the first station.
            dest: Official name of the second station.
            distance: New distance in meters (positive integer).

        Returns:
            int: Number of directed connections updated.

        Raises:
            StationNotFoundError: If a station does not exist.
            ValueError: If the distance is invalid or no connection exists.
        """
        for name in (source, dest):
            if name not in self.station_to_number:
                raise StationNotFoundError(f"Station '{name}' does not exist")
        if isinstance(distance, bool) or not isinstance(distance, int) or distance <= 0:
            raise ValueError("distance must be a positive integer (meters)")
        count = self.graph.update_edge_distance(self.station_to_number[source],
                                                self.station_to_number[dest],
                                                distance)
        if count == 0:
            raise ValueError(f"No connection between '{source}' and '{dest}'")
        for conn in self.connections:
            if {conn["source"], conn["dest"]} == {source, dest}:
                conn["distance"] = distance
        return count
