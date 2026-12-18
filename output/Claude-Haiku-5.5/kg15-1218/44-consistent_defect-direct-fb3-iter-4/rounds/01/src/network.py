"""Subway network management.

Responsibilities:
- Assign station numbers and build the Graph from the dataset.
- Standardize / resolve user-entered station and line names.
- Maintain station, line and distance data (add lines, rename or re-line
  stations, update distances).
- Run data integrity checks (coverage, connections, distances).

Connections in the dataset are interpreted as bidirectional: whenever the
reverse connection on the same line is not listed, it is added automatically.
"""

import difflib
import re

from data_loader import load_subway_data
from models import Edge, Graph

# Main lines that must be represented in the network.
REQUIRED_LINES = (
    "Line 1", "Line 2", "Line 4", "Line 5", "Line 6", "Line 8", "Line 10",
    "Line 13", "Line 14", "Line 15", "Changping Line", "Yizhuang Line",
    "Fangshan Line", "Airport Line",
)

# Representative stations of main lines used by the coverage check.
REPRESENTATIVE_STATIONS = {
    "Line 1": ("Pingguoyuan", "Sihui"),
    "Line 2": ("Xizhimen", "Dongzhimen"),
    "Line 4": ("Anheqiao North",),
    "Line 5": ("Songjiazhuang",),
    "Line 6": ("Beijing West Railway Station",),
    "Line 8": ("Shichahai",),
    "Line 10": ("Bagou",),
    "Line 13": ("Huilongguan",),
}

# Segments longer than this (meters) are flagged as suspicious.
MAX_REASONABLE_SEGMENT_M = 5000

# Minimum similarity ratio for fuzzy station-name matching.
FUZZY_MATCH_CUTOFF = 0.6


def _normalize_station(name):
    """Normalize a station name for comparison.

    Removes whitespace, lowercases, and strips a trailing '站' or 'station'.
    """
    text = re.sub(r"\s+", "", str(name)).lower()
    if text.endswith("station"):
        text = text[:-len("station")]
    elif text.endswith("站"):
        text = text[:-1]
    return text


def _normalize_line(name):
    """Normalize a line name for comparison (case and whitespace insensitive)."""
    return re.sub(r"\s+", "", str(name)).lower()


class SubwayNetwork:
    """Station registry plus the weighted directed Graph of the subway.

    Attributes:
        graph: The Graph instance holding edges and station line data.
        station_to_number: dict station name -> station number.
        number_to_station: dict station number -> station name.
        line_stations: dict line name -> list of station names in order.
    """

    def __init__(self, data=None):
        if data is None:
            data = load_subway_data()
        self.graph = Graph()
        self.station_to_number = {}
        self.number_to_station = {}
        self.line_stations = {}
        self._next_number = 0
        self._build(data)

    # ------------------------------------------------------------------
    # Construction
    # ------------------------------------------------------------------
    def _build(self, data):
        """Populate stations, lines and edges from the dataset dictionary."""
        for station in data.get("stations", []):
            self._register_station(station["name"], station.get("lines", []))

        for conn in data.get("connections", []):
            line = conn["line"]
            distance = int(conn["distance"])
            source_name = str(conn["source"]).strip()
            dest_name = str(conn["dest"]).strip()
            src = self._register_station(source_name, [line])
            dst = self._register_station(dest_name, [line])
            self._register_line_station(line, source_name)
            self._register_line_station(line, dest_name)
            self._ensure_edge(src, dst, distance, line)
            self._ensure_edge(dst, src, distance, line)

    def _ensure_edge(self, source, dest, distance, line):
        """Add an edge unless an identical one (same ends and line) exists."""
        for edge in self.graph.adjacent(source):
            if edge.dest == dest and edge.line == line:
                return
        self.graph.add_edge(Edge(source, dest, distance, line))

    def _register_station(self, name, lines=()):
        """Ensure a station exists, merge its lines, and return its number."""
        name = str(name).strip()
        if name not in self.station_to_number:
            number = self._next_number
            self._next_number += 1
            self.station_to_number[name] = number
            self.number_to_station[number] = name
            self.graph.add_vertex(number)
            self.graph.set_station_lines(name, [])

        current = self.graph.get_station_lines(name)
        for line in lines:
            if line not in current:
                current.append(line)
        self.graph.set_station_lines(name, current)
        return self.station_to_number[name]

    def _register_line_station(self, line, station_name):
        """Record that a station is served by a line, keeping order."""
        stations = self.line_stations.setdefault(line, [])
        if station_name not in stations:
            stations.append(station_name)

    # ------------------------------------------------------------------
    # Lookups and name standardization
    # ------------------------------------------------------------------
    def number_of(self, name):
        """Return the station number for an official station name.

        Raises:
            KeyError: If the station is unknown.
        """
        return self.station_to_number[name]

    def name_of(self, number):
        """Return the official station name for a station number."""
        return self.number_to_station[number]

    def station_names(self):
        """Return a sorted list of all official station names."""
        return sorted(self.station_to_number)

    def line_names(self):
        """Return a sorted list of all line names."""
        return sorted(self.line_stations)

    def lines_of(self, station_name):
        """Return the lines serving a station (by official name)."""
        return self.graph.get_station_lines(station_name)

    def _station_index(self):
        """Build a normalized-name -> official-name index."""
        index = {}
        for name in self.station_to_number:
            index.setdefault(_normalize_station(name), name)
        return index

    def resolve_station(self, raw_name):
        """Map user input to an official station name.

        Returns:
            (official_name, exact_match) tuple, where exact_match is False when
            the input was matched to the nearest station name; or None when no
            station is close enough.
        """
        norm = _normalize_station(raw_name)
        if not norm:
            return None
        index = self._station_index()
        if norm in index:
            return index[norm], True
        matches = difflib.get_close_matches(norm, list(index), n=1, cutoff=FUZZY_MATCH_CUTOFF)
        if matches:
            return index[matches[0]], False
        return None

    def match_line(self, raw_line):
        """Return the official line name matching user input, or None."""
        norm = _normalize_line(raw_line)
        for line in self.line_stations:
            if _normalize_line(line) == norm:
                return line
        return None

    # ------------------------------------------------------------------
    # Data updates
    # ------------------------------------------------------------------
    def add_line(self, line_name, station_names, distances, bidirectional=True):
        """Add a new line as a chain of stations.

        Args:
            line_name: Name of the new line (must not already exist).
            station_names: Ordered list of station names on the line.
            distances: Distances in meters between consecutive stations.
            bidirectional: If True, add connections in both directions.

        Raises:
            ValueError: On invalid or conflicting input.
        """
        line_name = str(line_name).strip()
        if not line_name:
            raise ValueError("Line name must not be empty")
        if self.match_line(line_name) is not None:
            raise ValueError(f"Line '{line_name}' already exists")
        names = [str(n).strip() for n in station_names]
        if len(names) < 2:
            raise ValueError("A line needs at least two stations")
        if len(distances) != len(names) - 1:
            raise ValueError("Number of distances must be one less than the number of stations")
        for d in distances:
            if isinstance(d, bool) or not isinstance(d, int) or d <= 0:
                raise ValueError("Distances must be positive integers (meters)")

        for i, distance in enumerate(distances):
            src = self._register_station(names[i], [line_name])
            dst = self._register_station(names[i + 1], [line_name])
            self._register_line_station(line_name, names[i])
            self._register_line_station(line_name, names[i + 1])
            self._ensure_edge(src, dst, distance, line_name)
            if bidirectional:
                self._ensure_edge(dst, src, distance, line_name)

    def update_station(self, name, new_name=None, lines=None):
        """Rename a station and/or replace its line affiliations.

        Raises:
            KeyError: If the station does not exist.
            ValueError: If the new name is already used.
        """
        if name not in self.station_to_number:
            raise KeyError(name)

        if lines is not None:
            new_lines = list(dict.fromkeys(lines))
            old_lines = self.graph.get_station_lines(name)
            for line in old_lines:
                if line not in new_lines and line in self.line_stations:
                    self.line_stations[line] = [s for s in self.line_stations[line] if s != name]
            self.graph.set_station_lines(name, new_lines)
            for line in new_lines:
                self._register_line_station(line, name)

        if new_name and new_name != name:
            new_name = str(new_name).strip()
            if new_name in self.station_to_number:
                raise ValueError(f"Station '{new_name}' already exists")
            number = self.station_to_number.pop(name)
            self.station_to_number[new_name] = number
            self.number_to_station[number] = new_name
            self.graph.station_lines[new_name] = self.graph.station_lines.pop(name, [])
            for stations in self.line_stations.values():
                for i, station in enumerate(stations):
                    if station == name:
                        stations[i] = new_name

    def update_distance(self, source_name, dest_name, distance, bidirectional=True):
        """Update the distance of an existing connection.

        Raises:
            KeyError: If a station is unknown.
            ValueError: If the connection does not exist or distance is invalid.
        """
        if isinstance(distance, bool) or not isinstance(distance, int) or distance <= 0:
            raise ValueError("Distance must be a positive integer (meters)")
        src = self.number_of(source_name)
        dst = self.number_of(dest_name)
        forward = self.graph.get_edge(src, dst)
        if forward is None:
            raise ValueError(f"No connection from '{source_name}' to '{dest_name}'")
        targets = [forward]
        if bidirectional:
            backward = self.graph.get_edge(dst, src)
            if backward is None:
                raise ValueError(f"No connection from '{dest_name}' to '{source_name}'")
            targets.append(backward)
        for edge in targets:
            edge.distance = distance

    # ------------------------------------------------------------------
    # Integrity checks
    # ------------------------------------------------------------------
    def check_integrity(self):
        """Run data integrity checks.

        Returns:
            list[str]: Human-readable issue descriptions; empty if none found.
        """
        issues = []

        # Coverage of main lines and representative stations.
        for line in REQUIRED_LINES:
            if self.match_line(line) is None:
                issues.append(f"Coverage: main line '{line}' is missing")
        for line, representatives in REPRESENTATIVE_STATIONS.items():
            for station in representatives:
                if station not in self.station_to_number:
                    issues.append(f"Coverage: representative station '{station}' of '{line}' is missing")

        # Station data.
        for name in self.station_to_number:
            if not self.graph.get_station_lines(name):
                issues.append(f"Station data: '{name}' has no line affiliation")

        # Connection and distance data.
        incoming = set()
        for edge in self.graph.edges():
            incoming.add(edge.dest)
            src_name = self.name_of(edge.source)
            dst_name = self.name_of(edge.dest)
            label = f"{src_name} -> {dst_name} ({edge.line})"

            if not isinstance(edge.weight, (int, float)) or edge.weight <= 0:
                issues.append(f"Distance: non-positive distance on {label}")
            elif edge.weight > MAX_REASONABLE_SEGMENT_M:
                issues.append(f"Distance: suspiciously long segment {edge.weight} m on {label}")

            if edge.line not in self.line_stations:
                issues.append(f"Connection: line '{edge.line}' has no station list for {label}")
            if edge.line not in self.graph.get_station_lines(src_name):
                issues.append(f"Connection: '{src_name}' is not registered on line '{edge.line}'")
            if edge.line not in self.graph.get_station_lines(dst_name):
                issues.append(f"Connection: '{dst_name}' is not registered on line '{edge.line}'")
            if self.graph.get_edge(edge.dest, edge.source) is None:
                issues.append(f"Connection: no reverse connection for {label}")

        # Isolated stations.
        for vertex in self.graph.vertices():
            if not self.graph.adjacent(vertex) and vertex not in incoming:
                issues.append(f"Connection: station '{self.name_of(vertex)}' is isolated")

        return issues
