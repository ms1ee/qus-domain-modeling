"""
Subway network service.

``SubwayNetwork`` owns the graph, the station name/number mappings and the
line registry. It loads the dataset, resolves user-supplied station names,
plans routes, applies data updates and performs data integrity checks.
"""

import difflib
import re

from data_loader import DATA_FILE_PATH, load_subway_data
from models import (
    DataError,
    DataUpdateError,
    Edge,
    Graph,
    IntegrityCheckResult,
    InvalidQueryError,
    Line,
    PathNotFoundError,
    Route,
    StationNotFoundError,
)
from pathfinding import MODE_COMPREHENSIVE, PathfindingConfig, ShortestPath

# Main lines that the station data is expected to cover.
REQUIRED_LINES = (
    "Line 1", "Line 2", "Line 4", "Line 5", "Line 6", "Line 8", "Line 10",
    "Line 13", "Line 14", "Line 15", "Changping Line", "Yizhuang Line",
    "Fangshan Line", "Airport Line",
)

# Distances above this value are reported as suspicious by the integrity check.
SUSPICIOUS_DISTANCE_METERS = 6000.0

# Minimum similarity ratio used when matching unknown station names.
FUZZY_MATCH_CUTOFF = 0.6

_WHITESPACE_RE = re.compile(r"\s+")


def normalize_station_name(name):
    """
    Produce a comparison key for a station name.

    Lower-cases, collapses whitespace, unifies separators and strips the
    Chinese "station" suffix (站).
    """
    text = str(name).replace("\u3000", " ").strip()
    text = _WHITESPACE_RE.sub(" ", text).lower()
    text = text.replace("-", " ").replace("_", " ")
    text = _WHITESPACE_RE.sub(" ", text).strip()
    if text.endswith("站"):
        text = text[:-1].strip()
    return text


def _make_line_id(line_name):
    """Derive a stable identifier from a line name, e.g. 'Line 1' -> 'line_1'."""
    return _WHITESPACE_RE.sub("_", line_name.strip().lower())


def _validate_distance(distance):
    """Return the distance as a positive float or raise DataError."""
    try:
        value = float(distance)
    except (TypeError, ValueError) as exc:
        raise DataError(f"Invalid distance value: {distance!r}") from exc
    if value <= 0:
        raise DataError(f"Distance must be positive: {distance!r}")
    return value


class SubwayNetwork:
    """
    The Beijing Subway network model.

    Attributes:
        name: Display name of the network.
        graph: ``Graph`` holding station numbers as vertices.
        station_to_number: dict mapping station names to station numbers.
        number_to_station: dict mapping station numbers to station names.
        lines: dict mapping line names to ``Line`` objects.
        line_stations: dict mapping line names to ordered station name lists.
    """

    def __init__(self, name="Beijing Subway"):
        self.name = name
        self.graph = Graph()
        self.station_to_number = {}
        self.number_to_station = {}
        self.lines = {}
        self.line_stations = {}
        self._next_number = 1

    # -- properties -----------------------------------------------------------

    @property
    def station_count(self):
        """Number of stations in the network."""
        return len(self.station_to_number)

    @property
    def connection_count(self):
        """Number of directed connections in the network."""
        return self.graph.num_edges

    # -- construction ---------------------------------------------------------

    @classmethod
    def from_data(cls, data, name="Beijing Subway"):
        """Build a network from an already-loaded dataset dictionary."""
        network = cls(name)
        network.load_data(data)
        return network

    @classmethod
    def load_default(cls, path=DATA_FILE_PATH):
        """Build a network from the bundled ``subway_data.json`` file."""
        return cls.from_data(load_subway_data(path))

    def load_data(self, data):
        """
        Populate the network from the dataset.

        Raises:
            DataError: If the structure of the dataset is invalid.
        """
        if not isinstance(data, dict):
            raise DataError("Subway data must be a dictionary")
        stations = data.get("stations")
        connections = data.get("connections")
        if not isinstance(stations, list) or not isinstance(connections, list):
            raise DataError("Subway data must contain 'stations' and 'connections' lists")

        for item in stations:
            try:
                name = item["name"]
                lines = item.get("lines", [])
            except (KeyError, TypeError, AttributeError) as exc:
                raise DataError(f"Malformed station entry: {item!r}") from exc
            self.add_station(name, lines)

        for item in connections:
            try:
                source = item["source"]
                dest = item["dest"]
                distance = item["distance"]
                line = item["line"]
            except (KeyError, TypeError) as exc:
                raise DataError(f"Malformed connection entry: {item!r}") from exc
            self.add_connection(source, dest, distance, line)

    # -- mutation helpers -----------------------------------------------------

    def _register_line(self, line_name):
        """Ensure a line is present in the line registry."""
        if line_name not in self.lines:
            self.lines[line_name] = Line(name=line_name, line_id=_make_line_id(line_name))
            self.line_stations[line_name] = []

    def _number_of(self, station_name):
        """Return the station number for a name or raise DataUpdateError."""
        if station_name not in self.station_to_number:
            raise DataUpdateError(f"Station '{station_name}' is not in the network")
        return self.station_to_number[station_name]

    def add_station(self, name, lines=()):
        """
        Add a station, or merge lines into an existing station.

        Returns:
            str: The station number.
        """
        if name is None or not str(name).strip():
            raise DataError("Station name cannot be empty")
        clean = str(name).strip()
        lines = [line for line in lines if line]

        if clean in self.station_to_number:
            number = self.station_to_number[clean]
            merged = self.graph.get_station_lines(clean) + lines
            self.graph.set_station_lines(clean, merged)
        else:
            number = f"S{self._next_number:04d}"
            self._next_number += 1
            self.station_to_number[clean] = number
            self.number_to_station[number] = clean
            self.graph.add_vertex(number)
            self.graph.set_station_lines(clean, lines)

        for line in lines:
            self._register_line(line)
        return number

    def add_connection(self, source_name, dest_name, distance, line):
        """
        Add a directed connection between two stations on a line.

        If the same connection already exists, its distance is updated instead.

        Returns:
            Edge: The created or updated edge.
        """
        if not line:
            raise DataError("Connection must specify a line")
        meters = _validate_distance(distance)
        source = self.add_station(source_name, [line])
        dest = self.add_station(dest_name, [line])
        self._register_line(line)

        existing = self.graph.find_edges(source, dest, line)
        if existing:
            existing[0].distance = meters
            return existing[0]
        edge = Edge(source, dest, meters, line)
        self.graph.add_edge(edge)
        return edge

    def add_line(self, line_name, station_names, distances, line_id=None, bidirectional=True):
        """
        Add a new line with an ordered list of stations.

        Args:
            line_name: Name of the new line.
            station_names: Ordered station names (at least two).
            distances: Distances in meters between consecutive stations.
            line_id: Optional identifier (informational only).
            bidirectional: If True, also add the reverse direction of each segment.

        Raises:
            DataUpdateError: If the line is already present or input is invalid.
        """
        if not line_name or not line_name.strip():
            raise DataUpdateError("Line name cannot be empty")
        if line_name in self.lines:
            raise DataUpdateError(f"Line '{line_name}' already exists")
        if len(station_names) < 2:
            raise DataUpdateError("A line needs at least two stations")
        if len(distances) != len(station_names) - 1:
            raise DataUpdateError("Expected one distance per consecutive station pair")

        self._register_line(line_name)
        if line_id:
            self.lines[line_name] = Line(name=line_name, line_id=line_id)

        for i in range(len(station_names) - 1):
            a, b = station_names[i], station_names[i + 1]
            self.add_connection(a, b, distances[i], line_name)
            if bidirectional:
                self.add_connection(b, a, distances[i], line_name)

        ordered = self.line_stations[line_name]
        for station in station_names:
            if station.strip() not in ordered:
                ordered.append(station.strip())

    def update_station(self, old_name, new_name=None, lines=None):
        """
        Rename a station and/or replace its line membership.

        Returns:
            str: The (possibly new) station name.
        """
        number = self._number_of(old_name)
        current = old_name
        if new_name and new_name.strip() and new_name.strip() != old_name:
            new_clean = new_name.strip()
            if new_clean in self.station_to_number:
                raise DataUpdateError(f"Station '{new_clean}' already exists")
            self.station_to_number.pop(old_name)
            self.station_to_number[new_clean] = number
            self.number_to_station[number] = new_clean
            self.graph.station_lines[new_clean] = self.graph.station_lines.pop(old_name, [])
            for line_name, stations in self.line_stations.items():
                self.line_stations[line_name] = [
                    new_clean if s == old_name else s for s in stations
                ]
            current = new_clean

        if lines is not None:
            self.graph.set_station_lines(current, list(lines))
            for line in lines:
                if line:
                    self._register_line(line)
        return current

    def update_distance(self, from_name, to_name, distance_meters, line=None, bidirectional=False):
        """
        Update the distance of an existing connection.

        Returns:
            int: Number of edges updated.

        Raises:
            DataUpdateError: If no matching connection exists.
        """
        meters = _validate_distance(distance_meters)
        a = self._number_of(from_name)
        b = self._number_of(to_name)
        updated = self.graph.update_edge_distance(a, b, meters, line)
        if bidirectional:
            updated += self.graph.update_edge_distance(b, a, meters, line)
        if updated == 0:
            raise DataUpdateError(f"No connection found between '{from_name}' and '{to_name}'")
        return updated

    # -- name resolution ------------------------------------------------------

    def resolve_station(self, raw_name, role="Starting"):
        """
        Map user input to an official station name.

        Returns:
            tuple: (official_name, corrected) where ``corrected`` is True when the
                input was not an exact official name and was matched to the
                nearest station.

        Raises:
            InvalidQueryError: If the input is empty.
            StationNotFoundError: If no station is close enough to the input.
        """
        if raw_name is None or not str(raw_name).strip():
            raise InvalidQueryError(f"{role} station name cannot be empty")
        name = str(raw_name).strip()
        if name in self.station_to_number:
            return name, False

        index = {}
        for official in self.station_to_number:
            index.setdefault(normalize_station_name(official), official)

        key = normalize_station_name(name)
        if key in index:
            return index[key], True

        matches = difflib.get_close_matches(key, list(index.keys()), n=1, cutoff=FUZZY_MATCH_CUTOFF)
        if matches:
            return index[matches[0]], True
        raise StationNotFoundError(name, role)

    # -- queries ----------------------------------------------------------------

    def get_station_lines(self, station_name):
        """Return the lines serving a station."""
        return self.graph.get_station_lines(station_name)

    def list_lines(self):
        """Return all line names in sorted order."""
        return sorted(self.lines.keys())

    def plan_route(self, start_name, end_name, mode=MODE_COMPREHENSIVE,
                   max_transfers=None, line_preference=None):
        """
        Compute the best route between two stations.

        Args:
            start_name: Starting station (name or close match).
            end_name: Ending station (name or close match).
            mode: Path query mode.
            max_transfers: Optional transfer limit.
            line_preference: Optional preferred line(s); a list or a
                comma-separated string.

        Returns:
            Route: The computed route.

        Raises:
            InvalidQueryError, StationNotFoundError, PathNotFoundError.
        """
        start, _ = self.resolve_station(start_name, "Starting")
        end, _ = self.resolve_station(end_name, "Ending")
        if start == end:
            raise InvalidQueryError("Starting station cannot be the same as the ending station")

        if isinstance(line_preference, str):
            preferred = [part.strip() for part in line_preference.split(",") if part.strip()]
        else:
            preferred = [line for line in (line_preference or []) if line]

        config = PathfindingConfig(mode=mode, max_transfers=max_transfers, preferred_lines=preferred)
        source_number = self.station_to_number[start]
        target_number = self.station_to_number[end]

        try:
            finder = ShortestPath(self.graph, source_number, config)
            numbers, edges = finder.path_with_edges(target_number)
            transfers = finder.get_transfer_count(target_number)
        except PathNotFoundError as exc:
            raise PathNotFoundError(
                f"No route found from '{start}' to '{end}' under the given constraints"
            ) from exc

        names = [self.number_to_station[number] for number in numbers]
        total_distance = sum(edge.distance for edge in edges)
        lines_used = list(dict.fromkeys(edge.line for edge in edges))

        return Route(
            station_sequence=names,
            total_distance_meters=total_distance,
            transfer_count=transfers,
            mode=mode,
            edges=edges,
            transfer_stations=self._transfer_details(names, edges),
            lines_used=lines_used,
        )

    def _transfer_details(self, names, edges):
        """Identify transfer stations along a route and the lines involved."""
        details = []
        for i in range(1, len(edges)):
            previous_line = edges[i - 1].line
            next_line = edges[i].line
            if previous_line != next_line:
                station = names[i]
                involved = [previous_line, next_line] + self.get_station_lines(station)
                details.append((station, list(dict.fromkeys(involved))))
        return details

    # -- integrity --------------------------------------------------------------

    def check_integrity(self):
        """
        Run data integrity checks.

        Checks performed:
            * coverage of the main lines,
            * consistency between station mappings and the graph,
            * connection validity (no dangling, duplicate or self connections),
            * distance accuracy (positive, plausible and symmetric where expected),
            * isolated stations.

        Returns:
            IntegrityCheckResult
        """
        result = IntegrityCheckResult()

        if not self.station_to_number:
            result.add_error("No stations loaded")
            return result

        result.add_info(
            f"Loaded {self.station_count} stations, {self.connection_count} connections, "
            f"{len(self.lines)} lines"
        )

        # Coverage of main lines.
        for line_name in REQUIRED_LINES:
            if line_name not in self.lines:
                result.add_warning(f"Main line '{line_name}' is not covered by the station data")

        # Mapping consistency.
        for name, number in self.station_to_number.items():
            if self.number_to_station.get(number) != name:
                result.add_error(f"Station mapping mismatch for '{name}' ({number})")
            if not self.graph.has_vertex(number):
                result.add_error(f"Station '{name}' ({number}) is missing from the graph")
        for number in self.graph.vertices():
            if number not in self.number_to_station:
                result.add_error(f"Graph vertex {number} has no station name")

        # Connection checks.
        incoming = set()
        seen = set()
        for edge in self.graph.edges():
            incoming.add(edge.dest)
            source_name = self.number_to_station.get(edge.source)
            dest_name = self.number_to_station.get(edge.dest)
            if source_name is None or dest_name is None:
                result.add_error(f"Connection {edge} references an unknown station")
                continue
            label = f"{source_name} -> {dest_name} ({edge.line})"
            if edge.source == edge.dest:
                result.add_error(f"Self connection at '{source_name}' on {edge.line}")
            key = (edge.source, edge.dest, edge.line)
            if key in seen:
                result.add_error(f"Duplicate connection {label}")
            seen.add(key)

            if edge.distance <= 0:
                result.add_error(f"Non-positive distance for {label}: {edge.distance}")
            elif edge.distance > SUSPICIOUS_DISTANCE_METERS:
                result.add_warning(f"Unusually long distance for {label}: {edge.distance:.0f} m")

            if edge.line not in self.get_station_lines(source_name) or \
                    edge.line not in self.get_station_lines(dest_name):
                result.add_warning(f"Line {edge.line} is not listed for both stations of {label}")

            reverse = self.graph.find_edges(edge.dest, edge.source, edge.line)
            if not reverse:
                result.add_warning(f"No reverse direction for {label}")
            elif abs(reverse[0].distance - edge.distance) > 1e-6:
                result.add_warning(
                    f"Distance mismatch between directions of {label}: "
                    f"{edge.distance:.0f} m vs {reverse[0].distance:.0f} m"
                )

        # Isolated stations.
        for name, number in self.station_to_number.items():
            if not self.graph.adjacent(number) and number not in incoming:
                result.add_warning(f"Station '{name}' has no connections")

        if result.passed:
            result.add_info("Data integrity check completed without errors")
        return result
