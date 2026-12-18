"""Subway network model: station registry, graph construction and data maintenance.

``SubwayNetwork`` owns the mapping between station names and station numbers
(numbers are assigned here, not by ``Graph``), builds the weighted undirected
graph from the dataset, and offers data-management operations: adding lines,
modifying stations, updating distances, and running integrity checks.
"""

import math
import re
from collections import deque

from data_loader import load_subway_data
from models import Edge, Graph

MAIN_LINES = (
    "Line 1", "Line 2", "Line 4", "Line 5", "Line 6", "Line 8", "Line 10",
    "Line 13", "Line 14", "Line 15", "Changping Line", "Yizhuang Line",
    "Fangshan Line", "Airport Line",
)

# Well-known interchange/representative stations used for coverage checks.
REPRESENTATIVE_STATIONS = ("西直门", "东直门", "国贸", "西单", "建国门", "复兴门", "北京站")

# Plausibility range for a single inter-station distance (meters).
MIN_REASONABLE_DISTANCE_M = 200
MAX_REASONABLE_DISTANCE_M = 12000

_WHITESPACE_RE = re.compile(r"\s+")


class StationNotFoundError(ValueError):
    """Raised when a station name cannot be matched to a station of the network."""


def normalize_station_key(name):
    """Return a comparison key for a station name (ignores case, spaces and a trailing '站')."""
    text = _WHITESPACE_RE.sub("", str(name)).lower()
    if text.endswith("站"):
        text = text[:-1]
    return text


def _clean_text(value, what):
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{what} must be a non-empty string, got {value!r}")
    return value.strip()


def _check_distance(value):
    """Validate a distance in meters and return it as a positive int."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"Distance must be a number of meters, got {value!r}")
    if isinstance(value, float):
        if not math.isfinite(value):
            raise ValueError("Distance must be finite")
        value = round(value)
    distance = int(value)
    if distance <= 0:
        raise ValueError(f"Distance must be positive, got {distance}")
    return distance


class SubwayNetwork:
    """Beijing Subway network with station registry, graph and maintenance operations."""

    def __init__(self, data=None):
        if data is None:
            data = load_subway_data()
        if not isinstance(data, dict):
            raise ValueError("Network data must be a dict")
        if not isinstance(data.get("stations", []), list) or not isinstance(data.get("connections", []), list):
            raise ValueError("'stations' and 'connections' must be lists")

        self.station_to_number = {}
        self.number_to_station = {}
        self.graph = Graph()
        self.line_stations = {}          # line name -> ordered list of station names
        self._connections = []           # raw connection records (names, distance, line)
        self._declared_stations = set()  # names listed in the 'stations' section
        self._build_issues = []          # (severity, message) collected while building
        self._next_number = 0
        self._build(data)

    # ------------------------------------------------------------------ build
    def _build(self, data):
        for index, station in enumerate(data.get("stations", [])):
            try:
                if not isinstance(station, dict):
                    raise ValueError("station entry must be an object")
                name = _clean_text(station.get("name"), "Station name")
                raw_lines = station.get("lines", [])
                if not isinstance(raw_lines, list):
                    raise ValueError("'lines' must be a list")
                lines = [_clean_text(line, "Line name") for line in raw_lines]
                if name in self._declared_stations:
                    self._build_issues.append(("WARNING", f"Duplicate station entry '{name}'; lines merged"))
                self._declared_stations.add(name)
                self._register_station(name, lines)
            except (ValueError, TypeError, AttributeError) as exc:
                self._build_issues.append(("ERROR", f"Skipped station entry #{index}: {exc}"))

        for index, conn in enumerate(data.get("connections", [])):
            try:
                if not isinstance(conn, dict):
                    raise ValueError("connection entry must be an object")
                self._add_connection(conn.get("source"), conn.get("dest"),
                                     conn.get("distance"), conn.get("line"), from_data=True)
            except (ValueError, TypeError, AttributeError) as exc:
                self._build_issues.append(("ERROR", f"Skipped connection #{index}: {exc}"))

    def _register_station(self, name, lines=()):
        """Return the number of station ``name``, creating it if necessary; merges ``lines``."""
        if name in self.station_to_number:
            current = self.graph.station_lines.setdefault(name, [])
            for line in lines:
                if line not in current:
                    current.append(line)
            return self.station_to_number[name]

        number = self._next_number
        self._next_number += 1
        self.station_to_number[name] = number
        self.number_to_station[number] = name
        unique_lines = []
        for line in lines:
            if line not in unique_lines:
                unique_lines.append(line)
        self.graph.set_station_lines(name, unique_lines)
        self.graph.add_vertex(number)
        return number

    def _add_connection(self, source, dest, distance, line, from_data=False):
        """Add a connection between two stations on a line."""
        source = _clean_text(source, "Source station")
        dest = _clean_text(dest, "Destination station")
        line = _clean_text(line, "Line name")
        if source == dest:
            raise ValueError(f"Connection from '{source}' to itself is not allowed")
        distance = _check_distance(distance)

        if from_data:
            for name in (source, dest):
                if name not in self._declared_stations:
                    self._build_issues.append(
                        ("WARNING", f"Station '{name}' appears in connections but not in the stations list"))
                elif line not in self.graph.station_lines.get(name, []):
                    self._build_issues.append(
                        ("WARNING", f"Station '{name}' does not list line '{line}' although it is connected on it"))

        src_no = self._register_station(source, [line])
        dst_no = self._register_station(dest, [line])
        self.graph.add_edge(Edge(src_no, dst_no, distance, line))
        self._connections.append({"source": source, "dest": dest, "distance": distance, "line": line})

        members = self.line_stations.setdefault(line, [])
        for name in (source, dest):
            if name not in members:
                members.append(name)

    # ---------------------------------------------------------------- queries
    def station_names(self):
        """Return all station names in sorted order."""
        return sorted(self.station_to_number)

    def line_names(self):
        """Return all line names in sorted order."""
        return sorted(self.line_stations)

    def has_station(self, name):
        return name in self.station_to_number

    def standardize_station_name(self, raw):
        """Return the canonical station name matching ``raw``, or None if no match exists."""
        if raw is None:
            return None
        text = str(raw).strip()
        if text in self.station_to_number:
            return text
        key = normalize_station_key(text)
        if not key:
            return None
        for name in self.station_to_number:
            if normalize_station_key(name) == key:
                return name
        return None

    def resolve_station_name(self, raw):
        """Return the canonical station name or raise ``StationNotFoundError``."""
        name = self.standardize_station_name(raw)
        if name is None:
            raise StationNotFoundError(f"Station '{raw}' does not exist, please check the station name")
        return name

    def get_station_number(self, name):
        return self.station_to_number[self.resolve_station_name(name)]

    def get_station_name(self, number):
        return self.number_to_station[number]

    def get_lines(self, name):
        """Return the list of lines serving the station."""
        return list(self.graph.station_lines.get(self.resolve_station_name(name), []))

    def is_transfer_station(self, name):
        """Return True if the station is served by more than one line."""
        return len(self.get_lines(name)) > 1

    def transfer_stations(self):
        """Return ``dict[station name, list[line]]`` for all interchange stations."""
        result = {}
        for name in self.station_names():
            lines = self.graph.station_lines.get(name, [])
            if len(lines) > 1:
                result[name] = list(lines)
        return result

    def get_line_stations(self, line):
        """Return the ordered station names of a line (empty list if unknown)."""
        return list(self.line_stations.get(line, []))

    # ------------------------------------------------------- data management
    def add_line(self, line_name, station_names, distances):
        """Add a new line through the ordered ``station_names``.

        Unknown stations are created; existing stations are linked to the new line.

        Args:
            line_name: Name of the new line (must not exist yet).
            station_names: Ordered list of at least two distinct station names.
            distances: Distances in meters between consecutive stations.
        """
        line_name = _clean_text(line_name, "Line name")
        if line_name in self.line_stations:
            raise ValueError(f"Line '{line_name}' already exists")
        names = [_clean_text(n, "Station name") for n in station_names]
        if len(names) < 2:
            raise ValueError("A line needs at least two stations")
        if len(set(names)) != len(names):
            raise ValueError("Station names on a line must be distinct")
        if len(distances) != len(names) - 1:
            raise ValueError("Exactly one distance per consecutive station pair is required")
        checked = [_check_distance(d) for d in distances]
        for i in range(len(names) - 1):
            self._add_connection(names[i], names[i + 1], checked[i], line_name)

    def update_station(self, name, new_name=None, lines=None):
        """Rename a station and/or replace its list of lines.

        Returns:
            str: The (possibly new) canonical station name.
        """
        current = self.resolve_station_name(name)
        number = self.station_to_number[current]

        if lines is not None:
            new_lines = []
            for line in lines:
                cleaned = _clean_text(line, "Line name")
                if cleaned not in new_lines:
                    new_lines.append(cleaned)
            served = {edge.line for edge in self.graph.adj.get(number, [])}
            missing = sorted(served - set(new_lines))
            if missing:
                raise ValueError(f"Station '{current}' still has connections on: {', '.join(missing)}")
        else:
            new_lines = None

        if new_name is not None:
            target = _clean_text(new_name, "New station name")
            if target != current:
                if target in self.station_to_number:
                    raise ValueError(f"Station '{target}' already exists")
                del self.station_to_number[current]
                self.station_to_number[target] = number
                self.number_to_station[number] = target
                self.graph.station_lines[target] = self.graph.station_lines.pop(current, [])
                for members in self.line_stations.values():
                    for i, member in enumerate(members):
                        if member == current:
                            members[i] = target
                for record in self._connections:
                    if record["source"] == current:
                        record["source"] = target
                    if record["dest"] == current:
                        record["dest"] = target
                if current in self._declared_stations:
                    self._declared_stations.discard(current)
                self._declared_stations.add(target)
                current = target

        if new_lines is not None:
            self.graph.station_lines[current] = new_lines
        return current

    def update_distance(self, source, dest, distance, line=None):
        """Update the distance between two directly connected stations.

        Args:
            source: First station name.
            dest: Second station name.
            distance: New distance in meters (positive integer).
            line: Optionally restrict the update to connections of this line.

        Returns:
            int: Number of connections updated.
        """
        src_name = self.resolve_station_name(source)
        dst_name = self.resolve_station_name(dest)
        value = _check_distance(distance)
        src_no = self.station_to_number[src_name]
        dst_no = self.station_to_number[dst_name]
        edges = [e for e in self.graph.find_edges(src_no, dst_no) if line is None or e.line == line]
        if not edges:
            raise ValueError(f"No connection between '{src_name}' and '{dst_name}'"
                             + (f" on line '{line}'" if line else ""))
        for edge in edges:
            edge.set_distance(value)
        for record in self._connections:
            if {record["source"], record["dest"]} == {src_name, dst_name} and (line is None or record["line"] == line):
                record["distance"] = value
        return len(edges)

    def to_dict(self):
        """Export the current network in the same layout as ``subway_data.json``."""
        stations = [{"name": name, "lines": list(self.graph.station_lines.get(name, []))}
                    for name in self.station_to_number]
        connections = [dict(record) for record in self._connections]
        return {"stations": stations, "connections": connections}

    # ------------------------------------------------------ integrity checks
    def _connected_components(self):
        seen = set()
        components = []
        for vertex, edges in self.graph.adj.items():
            if not edges or vertex in seen:
                continue
            component = []
            queue = deque([vertex])
            seen.add(vertex)
            while queue:
                node = queue.popleft()
                component.append(node)
                for edge in self.graph.adj[node]:
                    other = edge.other(node)
                    if other not in seen:
                        seen.add(other)
                        queue.append(other)
            components.append(component)
        return components

    def check_integrity(self):
        """Run data integrity checks.

        Returns:
            list[tuple[str, str]]: ``(severity, message)`` pairs, where severity is
            ``"ERROR"`` or ``"WARNING"``. An empty list means the data passed.
        """
        issues = list(self._build_issues)

        # 1. Coverage of main lines and representative stations.
        for line in MAIN_LINES:
            if line not in self.line_stations:
                issues.append(("WARNING", f"Main line '{line}' is not present in the network data"))
        for station in REPRESENTATIVE_STATIONS:
            if station not in self.station_to_number:
                issues.append(("WARNING", f"Representative station '{station}' is missing"))

        # 2. Stations without any connection.
        for name in self.station_names():
            number = self.station_to_number[name]
            if not self.graph.adj.get(number):
                issues.append(("WARNING", f"Station '{name}' has no connections"))
            if not self.graph.station_lines.get(name):
                issues.append(("WARNING", f"Station '{name}' does not belong to any line"))

        # 3. Connection integrity and distance accuracy.
        seen_pairs = set()
        for record in self._connections:
            src, dst, line = record["source"], record["dest"], record["line"]
            if src not in self.station_to_number or dst not in self.station_to_number:
                issues.append(("ERROR", f"Connection {src} - {dst} references an unknown station"))
                continue
            if src == dst:
                issues.append(("ERROR", f"Self-loop connection at '{src}'"))
            key = (frozenset((src, dst)), line)
            if key in seen_pairs:
                issues.append(("WARNING", f"Duplicate connection {src} - {dst} on '{line}'"))
            seen_pairs.add(key)
            distance = record["distance"]
            if isinstance(distance, bool) or not isinstance(distance, int) or distance <= 0:
                issues.append(("ERROR", f"Invalid distance {distance!r} for {src} - {dst}"))
            elif distance < MIN_REASONABLE_DISTANCE_M or distance > MAX_REASONABLE_DISTANCE_M:
                issues.append(("WARNING", f"Suspicious distance {distance} m for {src} - {dst} on '{line}'"))

        # 4. Consistency between declared station lines and actual connections.
        for name in self.station_names():
            number = self.station_to_number[name]
            served = {edge.line for edge in self.graph.adj.get(number, [])}
            declared = set(self.graph.station_lines.get(name, []))
            for line in sorted(declared - served):
                issues.append(("WARNING", f"Station '{name}' lists line '{line}' but has no connection on it"))
            for line in sorted(served - declared):
                issues.append(("WARNING", f"Station '{name}' has a connection on '{line}' but does not list it"))

        # 5. Connectivity of the network.
        components = self._connected_components()
        if len(components) > 1:
            issues.append(("WARNING", f"Network is split into {len(components)} disconnected components"))

        return issues
