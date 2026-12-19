"""
Subway network management.

SubwayNetwork builds the weighted directed graph from the dataset, maps
station names to station numbers, resolves user-entered station names,
supports data updates (new lines, station modification, distance changes)
and runs data integrity checks.
"""

import difflib
import re
import unicodedata
from collections import deque

from models import Edge, Graph

# Main lines that must be covered by the dataset (PRD section 4.1).
REQUIRED_LINES = [
    "Line 1", "Line 2", "Line 4", "Line 5", "Line 6", "Line 8", "Line 10",
    "Line 13", "Line 14", "Line 15", "Changping Line", "Yizhuang Line",
    "Fangshan Line", "Airport Line",
]
# Distances outside this range between adjacent stations are reported as suspicious.
MIN_PLAUSIBLE_DISTANCE_M = 100
MAX_PLAUSIBLE_DISTANCE_M = 10000
# Similarity threshold for matching unknown station names to the nearest station.
FUZZY_MATCH_CUTOFF = 0.6


class StationNotFoundError(LookupError):
    """Raised when a station name cannot be resolved."""

    def __init__(self, station_input, role=None):
        self.station_input = station_input
        self.role = role
        prefix = f"{role} station" if role else "Station"
        super().__init__(
            f"{prefix} '{station_input}' does not exist, please check the station name"
        )


def normalize_name(name):
    """Return a canonical comparison key for a station name."""
    text = unicodedata.normalize("NFKC", str(name)).lower()
    return re.sub(r"[\s\-_'\u2019.()]", "", text)


def _clean_name(value):
    text = str(value).strip()
    if not text:
        raise ValueError("Station and line names must not be empty")
    return text


def _to_int(value):
    """Convert a distance value to an integer number of meters."""
    if isinstance(value, bool):
        raise ValueError(f"Distance must be an integer number of meters, got {value!r}")
    if isinstance(value, int):
        return value
    if isinstance(value, float) and value.is_integer():
        return int(value)
    if isinstance(value, str) and value.strip().isdigit():
        return int(value.strip())
    raise ValueError(f"Distance must be an integer number of meters, got {value!r}")


class SubwayNetwork:
    """Container for the subway graph and its station/line metadata."""

    def __init__(self, data=None):
        """
        Args:
            data: Optional dict loaded from subway_data.json.
        """
        self.station_to_number = {}
        self.number_to_name = {}
        self.graph = Graph()
        # line name -> ordered list of station names
        self.lines = {}
        self._normalized = {}
        self._next_number = 0
        if data is not None:
            self.load(data)

    # ----- construction ------------------------------------------------------
    def load(self, data):
        """Populate the network from the dataset dictionary."""
        for station in data.get("stations", []):
            self._ensure_station(_clean_name(station["name"]), station.get("lines", []))

        connections = data.get("connections", [])
        # Pass 1: register every explicitly listed direction.
        for conn in connections:
            src = _clean_name(conn["source"])
            dst = _clean_name(conn["dest"])
            line = _clean_name(conn["line"])
            distance = _to_int(conn["distance"])
            self._add_listed_direction(src, dst, distance, line)
        # Pass 2: complete missing reverse directions so the network is usable
        # in both directions (the physical subway is bidirectional).
        for conn in connections:
            src = _clean_name(conn["source"])
            dst = _clean_name(conn["dest"])
            line = _clean_name(conn["line"])
            distance = _to_int(conn["distance"])
            a = self.station_to_number[src]
            b = self.station_to_number[dst]
            if not self.graph.find_edges(b, a, line):
                self.graph.add_edge(Edge(b, a, distance, line))

    def _ensure_station(self, name, lines=()):
        """Create the station if needed, merging in the given line names."""
        if name not in self.station_to_number:
            number = self._next_number
            self._next_number += 1
            self.station_to_number[name] = number
            self.number_to_name[number] = name
            self.graph.add_vertex(number)
            self._normalized[normalize_name(name)] = name
        merged = list(self.graph.station_lines.get(name, []))
        for line in lines:
            line_name = str(line).strip()
            if line_name and line_name not in merged:
                merged.append(line_name)
        self.graph.set_station_lines(name, merged)
        return self.station_to_number[name]

    def _register_line_station(self, line, name):
        stations = self.lines.setdefault(line, [])
        if name not in stations:
            stations.append(name)

    def _add_listed_direction(self, src, dst, distance, line):
        """Add a single directed edge if it does not already exist."""
        if src == dst:
            raise ValueError(f"Connection from '{src}' to itself is not allowed")
        if distance <= 0:
            raise ValueError(f"Distance between '{src}' and '{dst}' must be positive")
        a = self._ensure_station(src, [line])
        b = self._ensure_station(dst, [line])
        if not self.graph.find_edges(a, b, line):
            self.graph.add_edge(Edge(a, b, distance, line))
        self._register_line_station(line, src)
        self._register_line_station(line, dst)

    def _add_connection(self, src, dst, distance, line):
        """Add a connection in both directions (missing directions only)."""
        self._add_listed_direction(src, dst, distance, line)
        a = self.station_to_number[src]
        b = self.station_to_number[dst]
        if not self.graph.find_edges(b, a, line):
            self.graph.add_edge(Edge(b, a, distance, line))

    # ----- lookups -----------------------------------------------------------
    def number_of(self, name):
        """Return the station number for an exact official station name."""
        try:
            return self.station_to_number[name]
        except KeyError as exc:
            raise StationNotFoundError(name) from exc

    def name_of(self, number):
        """Return the official station name for a station number."""
        return self.number_to_name[number]

    def station_names(self):
        """Return all official station names, sorted."""
        return sorted(self.station_to_number)

    def lines_of(self, name):
        """Return the lines serving a station."""
        return list(self.graph.station_lines.get(name, []))

    def resolve_station(self, user_input, role=None):
        """
        Map user-entered text to an official station name.

        Resolution order: exact name, normalized name, then nearest match.

        Returns:
            tuple: (official_name, matched_approximately)

        Raises:
            StationNotFoundError: If no reasonable match exists.
        """
        text = str(user_input).strip()
        if not text:
            raise StationNotFoundError(text, role)
        if text in self.station_to_number:
            return text, False
        key = normalize_name(text)
        if key and key in self._normalized:
            return self._normalized[key], False
        if key:
            best = difflib.get_close_matches(
                key, list(self._normalized.keys()), n=1, cutoff=FUZZY_MATCH_CUTOFF
            )
            if best:
                return self._normalized[best[0]], True
        raise StationNotFoundError(text, role)

    # ----- data updates ------------------------------------------------------
    def add_line(self, line_name, stations, distances):
        """
        Add a new line.

        Args:
            line_name: Name of the new line (must not exist yet).
            stations: Ordered list of station names.
            distances: Distances in meters between consecutive stations.
        """
        line = _clean_name(line_name)
        if line in self.lines:
            raise ValueError(f"Line '{line}' already exists")
        names = [_clean_name(s) for s in stations]
        if len(names) < 2:
            raise ValueError("A line needs at least two stations")
        if len(set(names)) != len(names):
            raise ValueError("A line cannot list the same station twice")
        if len(distances) != len(names) - 1:
            raise ValueError("Number of distances must equal number of stations minus one")
        for name in names:
            self._ensure_station(name, [line])
        self.lines[line] = []
        for index, distance in enumerate(distances):
            self._add_connection(names[index], names[index + 1], _to_int(distance), line)
        for name in names:
            self._register_line_station(line, name)

    def _require_station(self, name):
        if name in self.station_to_number:
            return name
        return self.resolve_station(name)[0]

    def update_station(self, name, new_name=None, lines=None):
        """
        Modify a station's name and/or line affiliation.

        Returns:
            str: The station's official name after the update.
        """
        current = self._require_station(name)
        final = current
        if new_name is not None and _clean_name(new_name) != current:
            final = _clean_name(new_name)
            if final in self.station_to_number:
                raise ValueError(f"Station '{final}' already exists")
            number = self.station_to_number.pop(current)
            self.station_to_number[final] = number
            self.number_to_name[number] = final
            old_lines = self.graph.station_lines.pop(current, [])
            self.graph.set_station_lines(final, old_lines)
            for line_stations in self.lines.values():
                for index, station in enumerate(line_stations):
                    if station == current:
                        line_stations[index] = final
            self._normalized = {normalize_name(n): n for n in self.station_to_number}
        if lines is not None:
            self.graph.set_station_lines(final, [str(line) for line in lines])
        return final

    def update_distance(self, a, b, distance, line=None):
        """
        Update the distance between two adjacent stations (both directions).

        Returns:
            int: Number of directed edges updated.
        """
        name_a = self._require_station(a)
        name_b = self._require_station(b)
        value = _to_int(distance)
        if value <= 0:
            raise ValueError("Distance must be positive")
        count = 0
        for src, dst in ((name_a, name_b), (name_b, name_a)):
            for edge in self.graph.find_edges(self.station_to_number[src],
                                              self.station_to_number[dst], line):
                edge.distance = value
                count += 1
        if count == 0:
            raise ValueError(f"No connection between '{name_a}' and '{name_b}'")
        return count

    # ----- integrity checks --------------------------------------------------
    def _line_is_connected(self, line, names):
        if not names:
            return True
        start = self.station_to_number[names[0]]
        seen = {start}
        queue = deque([start])
        while queue:
            v = queue.popleft()
            for edge in self.graph.adj(v):
                if edge.line == line and edge.dest not in seen:
                    seen.add(edge.dest)
                    queue.append(edge.dest)
        return all(self.station_to_number[n] in seen for n in names)

    def check_integrity(self):
        """
        Run data integrity checks.

        Returns:
            tuple: (errors, warnings), each a list of human-readable strings.
        """
        errors = []
        warnings = []

        # Coverage of main lines.
        for line in REQUIRED_LINES:
            if line not in self.lines:
                warnings.append(f"Main line '{line}' is not covered by the dataset")
            elif len(self.lines[line]) < 2:
                errors.append(f"Line '{line}' has fewer than two stations")

        # Station data.
        for name, lines in self.graph.station_lines.items():
            number = self.station_to_number[name]
            if not lines:
                errors.append(f"Station '{name}' has no line affiliation")
            if not self.graph.adj(number) and not any(
                e.dest == number for e in self.graph.edges()
            ):
                warnings.append(f"Station '{name}' has no connections")

        # Connection and distance checks.
        for edge in self.graph.edges():
            src_name = self.number_to_name[edge.source]
            dst_name = self.number_to_name[edge.dest]
            label = f"'{src_name}' -> '{dst_name}' ({edge.line})"
            if edge.source == edge.dest:
                errors.append(f"Self-loop connection at '{src_name}'")
            if not isinstance(edge.distance, int) or edge.distance <= 0:
                errors.append(f"Invalid distance {edge.distance!r} for {label}")
            elif not (MIN_PLAUSIBLE_DISTANCE_M <= edge.distance <= MAX_PLAUSIBLE_DISTANCE_M):
                warnings.append(f"Suspicious distance {edge.distance} m for {label}")
            reverse = self.graph.find_edges(edge.dest, edge.source, edge.line)
            if not reverse:
                errors.append(f"Missing reverse direction for {label}")
            elif any(r.distance != edge.distance for r in reverse):
                errors.append(f"Inconsistent distances between directions for {label}")
            for name in (src_name, dst_name):
                if edge.line not in self.graph.station_lines.get(name, []):
                    warnings.append(f"Station '{name}' does not list line '{edge.line}'")

        # Per-line connectivity.
        for line, names in self.lines.items():
            if not self._line_is_connected(line, names):
                errors.append(f"Line '{line}' is disconnected")

        return errors, warnings
