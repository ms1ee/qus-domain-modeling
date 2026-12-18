"""Subway network model: station registry, graph construction and data management.

The ``SubwayNetwork`` class owns the mapping between official station names
and integer station numbers, builds the ``Graph`` from the dataset, performs
name standardisation, and supports data updates and integrity checks.
"""

import difflib
import math
import re
import unicodedata

from models import Edge, Graph

REPRESENTATIVE_LINES = (
    "Line 1",
    "Line 2",
    "Line 4",
    "Line 5",
    "Line 6",
    "Line 8",
    "Line 10",
    "Line 13",
    "Line 14",
    "Line 15",
    "Changping Line",
    "Yizhuang Line",
    "Fangshan Line",
    "Airport Line",
)

MIN_REASONABLE_DISTANCE_M = 100
MAX_REASONABLE_DISTANCE_M = 8000


class NetworkError(Exception):
    """Base class for network modelling and data management errors."""


class StationNotFoundError(NetworkError):
    """Raised when a station name cannot be resolved to a known station."""

    def __init__(self, query, suggestions=()):
        self.query = query
        self.suggestions = list(suggestions)
        super().__init__(f"Station '{query}' does not exist")


class LineNotFoundError(NetworkError):
    """Raised when a line name cannot be resolved to a known line."""

    def __init__(self, query, suggestions=()):
        self.query = query
        self.suggestions = list(suggestions)
        super().__init__(f"Line '{query}' does not exist")


def normalize_station_name(name):
    """Return a comparison key for a station name.

    The key ignores case, full-width/half-width differences, whitespace and
    a trailing "站" suffix, so "西单", "西单站" and " 西 单 " all match.
    """
    text = unicodedata.normalize("NFKC", str(name)).casefold()
    text = re.sub(r"\s+", "", text)
    if len(text) > 1 and text.endswith("站"):
        text = text[:-1]
    return text


def normalize_line_name(name):
    """Return a comparison key for a line name.

    "Line 1", "line1", "1" and "1号线" all map to "line1".
    """
    text = unicodedata.normalize("NFKC", str(name)).casefold()
    text = re.sub(r"\s+", "", text)
    if re.fullmatch(r"\d+", text):
        return f"line{text}"
    match = re.fullmatch(r"(\d+)号线", text)
    if match:
        return f"line{match.group(1)}"
    return text


def _validate_distance(distance):
    """Validate a distance in metres and return it as a positive integer."""
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise NetworkError(f"Distance must be a number of metres, got {distance!r}")
    if not math.isfinite(distance):
        raise NetworkError("Distance must be finite")
    meters = int(round(distance))
    if meters <= 0:
        raise NetworkError("Distance must be positive")
    return meters


class SubwayNetwork:
    """Subway network model built on top of ``Graph``.

    Station numbers are assigned in insertion order starting at 0.
    """

    def __init__(self):
        self.graph = Graph()
        self.station_to_number = {}
        self.number_to_station = {}
        self._next_number = 0
        self._station_index = {}
        self._line_names = []
        self._line_index = {}

    # ----- construction ---------------------------------------------------
    @classmethod
    def from_data(cls, data):
        """Build a network from a dataset dictionary.

        Raises:
            NetworkError: if station names are duplicated or invalid.
            StationNotFoundError: if a connection refers to an unknown station.
        """
        network = cls()
        for station in data.get("stations", []):
            network.add_station(station["name"], station.get("lines", []))
        for conn in data.get("connections", []):
            u = network.station_number(conn["source"])
            v = network.station_number(conn["dest"])
            line = network._register_line(str(conn["line"]).strip())
            # Distances are stored as given so that integrity checks can
            # report invalid values instead of silently hiding them.
            network.graph.add_edge(Edge(u, v, conn["distance"], line))
        return network

    # ----- line registry --------------------------------------------------
    def _register_line(self, line):
        """Register a line name and return its canonical spelling."""
        line = str(line).strip()
        key = normalize_line_name(line)
        if key not in self._line_index:
            self._line_index[key] = line
            self._line_names.append(line)
        return self._line_index[key]

    def line_names(self):
        """Return the list of canonical line names."""
        return list(self._line_names)

    def resolve_line(self, query):
        """Return the canonical line name matching ``query``.

        Raises:
            LineNotFoundError: if no line matches.
        """
        key = normalize_line_name(query) if query is not None else ""
        if key and key in self._line_index:
            return self._line_index[key]
        suggestions = difflib.get_close_matches(key, list(self._line_index), n=3, cutoff=0.6)
        raise LineNotFoundError(str(query).strip(), [self._line_index[s] for s in suggestions])

    # ----- station registry -----------------------------------------------
    def add_station(self, name, lines=()):
        """Add a new station and return its number.

        Raises:
            NetworkError: if the name is empty, duplicated, or clashes with an
                existing station after standardisation.
        """
        name = str(name).strip()
        if not name:
            raise NetworkError("Station name cannot be empty")
        if name in self.station_to_number:
            raise NetworkError(f"Station '{name}' already exists")
        key = normalize_station_name(name)
        if key in self._station_index:
            raise NetworkError(
                f"Station name '{name}' clashes with existing station '{self._station_index[key]}'"
            )

        number = self._next_number
        self._next_number += 1
        self.station_to_number[name] = number
        self.number_to_station[number] = name
        self._station_index[key] = name
        self.graph.add_vertex(number)

        unique_lines = []
        for line in lines:
            if not str(line).strip():
                continue
            canonical = self._register_line(line)
            if canonical not in unique_lines:
                unique_lines.append(canonical)
        self.graph.set_station_lines(name, unique_lines)
        return number

    def resolve_station(self, query):
        """Return the official station name matching ``query``.

        Raises:
            StationNotFoundError: if no station matches; the error carries
                close-match suggestions.
        """
        key = normalize_station_name(query) if query is not None else ""
        if key and key in self._station_index:
            return self._station_index[key]
        suggestions = difflib.get_close_matches(key, list(self._station_index), n=3, cutoff=0.6)
        raise StationNotFoundError(str(query).strip(), [self._station_index[s] for s in suggestions])

    def station_number(self, name):
        """Return the station number for a (standardised) station name."""
        return self.station_to_number[self.resolve_station(name)]

    def station_name(self, number):
        """Return the official station name for a station number."""
        return self.number_to_station[number]

    def station_names(self):
        """Return all station names ordered by station number."""
        return [self.number_to_station[n] for n in sorted(self.number_to_station)]

    def lines_of(self, name):
        """Return the list of lines serving the given station."""
        canonical = self.resolve_station(name)
        return list(self.graph.station_lines.get(canonical, []))

    def is_transfer_station(self, name):
        """Return True if the station is served by more than one line."""
        return len(self.lines_of(name)) > 1

    def transfer_stations(self):
        """Return names of all multi-line interchange stations."""
        return [n for n in self.station_names() if len(self.graph.station_lines.get(n, [])) > 1]

    def stations_on_line(self, line):
        """Return the names of all stations served by ``line``."""
        key = normalize_line_name(self.resolve_line(line))
        result = []
        for name in self.station_names():
            if any(normalize_line_name(l) == key for l in self.graph.station_lines.get(name, [])):
                result.append(name)
        return result

    # ----- connections ----------------------------------------------------
    def add_connection(self, source, dest, distance, line):
        """Add a connection between two existing stations and return the edge.

        Raises:
            NetworkError: for invalid distances or self-connections.
            StationNotFoundError: if either station is unknown.
        """
        u = self.station_number(source)
        v = self.station_number(dest)
        if u == v:
            raise NetworkError("A station cannot be connected to itself")
        meters = _validate_distance(distance)
        line = self._register_line(str(line))
        edge = Edge(u, v, meters, line)
        self.graph.add_edge(edge)
        return edge

    def add_line(self, line_name, station_names, distances):
        """Add a new line from an ordered list of stations.

        Existing stations are reused (and gain the new line); unknown names
        create new stations.

        Args:
            line_name: name of the new line.
            station_names: ordered station names along the line.
            distances: distances in metres between consecutive stations.

        Raises:
            NetworkError: if validation fails. Nothing is modified on error.
        """
        line = str(line_name).strip()
        if not line:
            raise NetworkError("Line name cannot be empty")
        if normalize_line_name(line) in self._line_index:
            raise NetworkError(f"Line '{line}' already exists")

        names = list(station_names)
        if len(names) < 2:
            raise NetworkError("A new line needs at least two stations")
        if len(distances) != len(names) - 1:
            raise NetworkError("Number of distances must be one less than number of stations")
        meters = [_validate_distance(d) for d in distances]

        resolved = []
        for raw in names:
            try:
                resolved.append(self.resolve_station(raw))
            except StationNotFoundError:
                text = str(raw).strip()
                if not text:
                    raise NetworkError("Station name cannot be empty")
                resolved.append(text)
        keys = [normalize_station_name(n) for n in resolved]
        if len(set(keys)) != len(keys):
            raise NetworkError("A line cannot visit the same station twice")

        canonical_line = self._register_line(line)
        for name in resolved:
            if name in self.station_to_number:
                current = list(self.graph.station_lines.get(name, []))
                if canonical_line not in current:
                    current.append(canonical_line)
                self.graph.set_station_lines(name, current)
            else:
                self.add_station(name, [canonical_line])

        for i, distance in enumerate(meters):
            self.add_connection(resolved[i], resolved[i + 1], distance, canonical_line)
        return canonical_line

    def update_distance(self, source, dest, distance, line=None):
        """Update the distance of existing connection(s) between two stations.

        Args:
            source, dest: station names.
            distance: new distance in metres.
            line: optional line to restrict the update to.

        Returns:
            int: number of connections updated.

        Raises:
            NetworkError: if no matching connection exists or distance invalid.
        """
        u = self.station_number(source)
        v = self.station_number(dest)
        meters = _validate_distance(distance)
        edges = self.graph.find_edges(u, v)
        if line is not None:
            canonical = self.resolve_line(line)
            edges = [e for e in edges if e.line == canonical]
        if not edges:
            raise NetworkError(
                f"No connection found between '{self.station_name(u)}' and '{self.station_name(v)}'"
            )
        for edge in edges:
            edge.weight = meters
        return len(edges)

    def update_station(self, station, new_name=None, lines=None):
        """Rename a station and/or replace its list of lines.

        Raises:
            NetworkError: if the new name is empty or already used.
            StationNotFoundError: if the station is unknown.
        """
        current = self.resolve_station(station)
        number = self.station_to_number[current]
        target = current
        new_key = None

        if new_name is not None:
            text = str(new_name).strip()
            if not text:
                raise NetworkError("New station name cannot be empty")
            new_key = normalize_station_name(text)
            existing = self._station_index.get(new_key)
            if existing is not None and existing != current:
                raise NetworkError(f"Station '{existing}' already uses that name")
            target = text

        if lines is not None:
            new_lines = []
            for line in lines:
                if not str(line).strip():
                    continue
                canonical = self._register_line(line)
                if canonical not in new_lines:
                    new_lines.append(canonical)
        else:
            new_lines = list(self.graph.station_lines.get(current, []))

        if target != current:
            del self.station_to_number[current]
            self.station_to_number[target] = number
            self.number_to_station[number] = target
            self._station_index.pop(normalize_station_name(current), None)
            self._station_index[new_key] = target
            self.graph.station_lines.pop(current, None)

        self.graph.set_station_lines(target, new_lines)
        return target

    # ----- export ---------------------------------------------------------
    def to_data(self):
        """Export the network as a dataset dictionary (same schema as the JSON file)."""
        stations = [
            {"name": name, "lines": list(self.graph.station_lines.get(name, []))}
            for name in self.station_names()
        ]
        connections = []
        edges = sorted(self.graph.edges(), key=lambda e: (e.source, e.dest, e.line))
        for edge in edges:
            connections.append({
                "source": self.number_to_station[edge.source],
                "dest": self.number_to_station[edge.dest],
                "distance": edge.weight,
                "line": edge.line,
            })
        return {"stations": stations, "connections": connections}

    # ----- integrity ------------------------------------------------------
    def _connected_components(self):
        """Return a list of connected components, each a list of station numbers."""
        seen = set()
        components = []
        for start in self.graph.vertices():
            if start in seen:
                continue
            seen.add(start)
            stack = [start]
            component = []
            while stack:
                vertex = stack.pop()
                component.append(vertex)
                for edge in self.graph.adj(vertex):
                    other = edge.other(vertex)
                    if other not in seen:
                        seen.add(other)
                        stack.append(other)
            components.append(component)
        return components

    def check_integrity(self):
        """Run data integrity checks.

        Returns:
            dict with keys ``errors``, ``warnings`` and ``info``, each a list of
            human-readable messages.
        """
        report = {"errors": [], "warnings": [], "info": []}
        names = self.station_names()

        # Station data coverage and format.
        for name in names:
            if not self.graph.station_lines.get(name):
                report["errors"].append(f"Station '{name}' has no line information")
            if name != name.strip():
                report["warnings"].append(f"Station name '{name}' has surrounding whitespace")

        present_keys = {
            normalize_line_name(line)
            for name in names
            for line in self.graph.station_lines.get(name, [])
        }
        for line in REPRESENTATIVE_LINES:
            if normalize_line_name(line) in present_keys:
                count = len(self.stations_on_line(line))
                report["info"].append(f"Line '{line}' is covered by {count} stations")
            else:
                report["warnings"].append(f"Representative line '{line}' is missing from the dataset")

        # Connection integrity and distance accuracy.
        seen_pairs = set()
        for edge in self.graph.edges():
            src = self.number_to_station[edge.source]
            dst = self.number_to_station[edge.dest]
            label = f"{src} -> {dst} ({edge.line})"

            if edge.source == edge.dest:
                report["errors"].append(f"Connection {label} links a station to itself")

            weight = edge.weight
            if isinstance(weight, bool) or not isinstance(weight, (int, float)) or weight <= 0:
                report["errors"].append(f"Connection {label} has invalid distance {weight!r}")
            elif weight < MIN_REASONABLE_DISTANCE_M or weight > MAX_REASONABLE_DISTANCE_M:
                report["warnings"].append(
                    f"Connection {label} has distance {weight} m outside the expected range"
                )

            line_key = normalize_line_name(edge.line)
            for endpoint in (edge.source, edge.dest):
                name = self.number_to_station[endpoint]
                served = self.graph.station_lines.get(name, [])
                if not any(normalize_line_name(l) == line_key for l in served):
                    report["errors"].append(
                        f"Connection {label} uses line '{edge.line}' not listed for station '{name}'"
                    )

            pair = (min(edge.source, edge.dest), max(edge.source, edge.dest), line_key)
            if pair in seen_pairs:
                report["warnings"].append(f"Duplicate connection {label}")
            seen_pairs.add(pair)

        # Isolated stations and connectivity.
        for name in names:
            if not self.graph.adj(self.station_to_number[name]):
                report["warnings"].append(f"Station '{name}' has no connections")
        components = self._connected_components()
        if len(components) > 1:
            report["warnings"].append(f"Network is split into {len(components)} connected components")

        report["info"].append(
            f"Dataset contains {len(names)} stations, {self.graph.num_edges} connections, "
            f"{len(self._line_names)} lines and {len(self.transfer_stations())} transfer stations"
        )
        return report
