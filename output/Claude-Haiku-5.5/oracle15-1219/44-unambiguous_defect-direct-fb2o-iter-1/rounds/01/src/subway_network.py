"""Subway network management: station registry, connections and data maintenance."""

import math
from collections import deque

from models import Edge, Graph, SubwayDataError, StationNotFoundError

# Main lines that must be present in a complete dataset.
REQUIRED_MAIN_LINES = (
    "Line 1", "Line 2", "Line 4", "Line 5", "Line 6", "Line 8", "Line 10",
    "Line 13", "Line 14", "Line 15", "Changping Line", "Yizhuang Line",
    "Fangshan Line", "Airport Line",
)

# Representative stations expected on some main lines (checked as warnings).
REPRESENTATIVE_STATIONS = {
    "Line 1": ("Pingguoyuan", "Tiananmen East", "Sihui East"),
    "Line 2": ("Xizhimen", "Dongzhimen", "Qianmen"),
    "Line 4": ("Beijing Zoo",),
    "Line 5": ("Songjiazhuang",),
    "Line 13": ("Xizhimen",),
}

# Adjacent-station distances above this value are reported as suspicious.
MAX_REASONABLE_DISTANCE_M = 8000


def _normalize_name(name):
    """Collapse whitespace in a station name."""
    return " ".join(str(name).split())


def _lookup_key(name):
    """Key used for case-insensitive, suffix-tolerant station name matching."""
    return _normalize_name(name).rstrip("站").strip().casefold()


def _validate_distance(distance):
    """Return distance as a positive int number of meters, or raise SubwayDataError."""
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise SubwayDataError("distance must be a number")
    if not math.isfinite(distance) or distance <= 0:
        raise SubwayDataError("distance must be a positive finite number")
    return int(round(distance))


class SubwayNetwork:
    """Station registry and weighted graph of the Beijing Subway.

    Station numbers are assigned here (the Graph does not assign them).

    Attributes:
        graph: the underlying Graph instance.
        load_issues: list of problems found while loading the raw data.
    """

    def __init__(self, data):
        self.graph = Graph()
        self.load_issues = []
        self._name_to_num = {}
        self._num_to_name = {}
        self._lookup = {}
        self._next_num = 0
        self._build(data)

    # ------------------------------------------------------------------ build
    def _build(self, data):
        """Populate stations and connections from the raw dataset."""
        for idx, station in enumerate(data.get("stations", [])):
            if not isinstance(station, dict) or not isinstance(station.get("name"), str):
                self.load_issues.append(f"station record #{idx} is malformed")
                continue
            lines = station.get("lines") or []
            if not isinstance(lines, list):
                self.load_issues.append(f"station '{station['name']}' has malformed line list")
                lines = []
            self._ensure_station(station["name"], lines)

        for idx, conn in enumerate(data.get("connections", [])):
            try:
                self._add_connection_record(conn)
            except SubwayDataError as exc:
                self.load_issues.append(f"connection record #{idx}: {exc}")

    def _add_connection_record(self, conn):
        """Validate a raw connection record and add it to the network."""
        if not isinstance(conn, dict):
            raise SubwayDataError("record is not an object")
        src = conn.get("source")
        dst = conn.get("dest")
        line = conn.get("line")
        if not isinstance(src, str) or not isinstance(dst, str):
            raise SubwayDataError("source and dest must be strings")
        if not isinstance(line, str) or not line.strip():
            raise SubwayDataError("line must be a non-empty string")
        self.add_connection(src, dst, conn.get("distance"), line)

    def _ensure_station(self, name, lines=()):
        """Return the station number for ``name``, creating the station if needed."""
        name = _normalize_name(name)
        if not name:
            raise SubwayDataError("station name must not be empty")
        official = self.resolve_station(name)
        if official is None:
            official = name
            num = self._next_num
            self._next_num += 1
            self._name_to_num[official] = num
            self._num_to_name[num] = official
            self._lookup[_lookup_key(official)] = official
            self.graph.add_node(num)
            self.graph.station_lines.setdefault(official, [])
        for line in lines:
            if isinstance(line, str) and line.strip():
                self._attach_line(official, line.strip())
        return self._name_to_num[official]

    def _attach_line(self, station_name, line):
        """Add a line to a station's line list if not already present."""
        lines = self.graph.station_lines.setdefault(station_name, [])
        if line not in lines:
            lines.append(line)

    # ------------------------------------------------------------ connections
    def _validate_connection(self, src, dst, distance, line):
        """Validate connection arguments and return the integer distance."""
        if not isinstance(src, str) or not isinstance(dst, str):
            raise SubwayDataError("source and dest must be station names")
        if not isinstance(line, str) or not line.strip():
            raise SubwayDataError("line must be a non-empty string")
        if self.resolve_station(src) is not None and self.resolve_station(src) == self.resolve_station(dst):
            raise SubwayDataError("a connection cannot join a station to itself")
        if _lookup_key(src) == _lookup_key(dst):
            raise SubwayDataError("a connection cannot join a station to itself")
        return _validate_distance(distance)

    def add_connection(self, src, dst, distance, line):
        """Add a connection between two stations on a line.

        Missing stations are created automatically. Duplicate connections
        (same endpoints and same line) are ignored.

        Returns:
            bool: True if a new connection was added, False if it already existed.
        """
        dist = self._validate_connection(src, dst, distance, line)
        line = line.strip()
        u = self._ensure_station(src, [line])
        v = self._ensure_station(dst, [line])
        for edge in self.graph.edges_between(u, v):
            if edge.line == line:
                return False
        self.graph.add_edge(Edge(u, v, dist, line))
        return True

    # ---------------------------------------------------------------- queries
    @staticmethod
    def _key(name):
        return _lookup_key(name)

    def resolve_station(self, raw):
        """Map a user-entered name to the official station name, or None if unknown."""
        if not isinstance(raw, str):
            return None
        return self._lookup.get(_lookup_key(raw))

    def has_station(self, name):
        """Return True if the name (after standardization) refers to a known station."""
        return self.resolve_station(name) is not None

    def number_of(self, name):
        """Return the station number for a name.

        Raises:
            StationNotFoundError: if the station does not exist.
        """
        official = self.resolve_station(name)
        if official is None:
            raise StationNotFoundError(f"station '{name}' does not exist")
        return self._name_to_num[official]

    def name_of(self, number):
        """Return the official station name for a station number."""
        return self._num_to_name[number]

    def station_names(self):
        """Return all official station names, sorted."""
        return sorted(self._name_to_num)

    def lines_of(self, name):
        """Return a copy of the line list of a station."""
        official = self.resolve_station(name)
        if official is None:
            raise StationNotFoundError(f"station '{name}' does not exist")
        return list(self.graph.station_lines.get(official, []))

    def line_names(self):
        """Return all line names known to the network, sorted."""
        names = set()
        for lines in self.graph.station_lines.values():
            names.update(lines)
        for edge in self.graph.edges():
            names.add(edge.line)
        return sorted(names)

    def stations_on_line(self, line):
        """Return the sorted names of stations served by a line."""
        return sorted(name for name, lines in self.graph.station_lines.items() if line in lines)

    def transfer_stations(self):
        """Return the sorted names of stations served by two or more lines."""
        return sorted(name for name, lines in self.graph.station_lines.items() if len(lines) >= 2)

    # ----------------------------------------------------------- maintenance
    def add_line(self, line_name, segments):
        """Add a new line.

        Args:
            line_name: name of the new line.
            segments: list of (source name, dest name, distance in meters) tuples
                describing adjacent station pairs of the line.

        Returns:
            int: number of connections added.

        Raises:
            ValueError: if the line already exists or the input is invalid.
        """
        if not isinstance(line_name, str) or not line_name.strip():
            raise ValueError("line name must be a non-empty string")
        line_name = line_name.strip()
        if line_name in self.line_names():
            raise ValueError(f"line '{line_name}' already exists")
        if not segments:
            raise ValueError("at least one segment is required")
        for src, dst, dist in segments:
            self._validate_connection(src, dst, dist, line_name)
        added = 0
        for src, dst, dist in segments:
            if self.add_connection(src, dst, dist, line_name):
                added += 1
        return added

    def update_station(self, name, new_name=None, lines=None):
        """Rename a station and/or replace its line list.

        Returns:
            str: the official name of the station after the update.

        Raises:
            StationNotFoundError: if the station does not exist.
            ValueError: if the new name is invalid or already used by another station.
        """
        official = self.resolve_station(name)
        if official is None:
            raise StationNotFoundError(f"station '{name}' does not exist")
        num = self._name_to_num[official]

        if new_name is not None:
            new = _normalize_name(new_name)
            if not new:
                raise ValueError("new station name must not be empty")
            existing = self.resolve_station(new)
            if existing is not None and existing != official:
                raise ValueError(f"station '{existing}' already exists")
            if new != official:
                self._lookup.pop(_lookup_key(official), None)
                self._name_to_num.pop(official)
                self._name_to_num[new] = num
                self._num_to_name[num] = new
                self.graph.station_lines[new] = self.graph.station_lines.pop(official)
                self._lookup[_lookup_key(new)] = new
                official = new

        if lines is not None:
            cleaned = []
            for line in lines:
                if isinstance(line, str) and line.strip() and line.strip() not in cleaned:
                    cleaned.append(line.strip())
            self.graph.set_station_lines(official, cleaned)
        return official

    def update_distance(self, src, dst, distance, line=None):
        """Update the distance of connection(s) between two stations.

        Returns:
            int: number of connections updated.

        Raises:
            StationNotFoundError: if a station does not exist.
            SubwayDataError: if the distance is invalid.
            ValueError: if no matching connection exists.
        """
        u = self.number_of(src)
        v = self.number_of(dst)
        dist = _validate_distance(distance)
        edges = [e for e in self.graph.edges_between(u, v) if line is None or e.line == line]
        if not edges:
            raise ValueError(f"no connection between '{src}' and '{dst}'")
        for edge in edges:
            edge.distance = dist
        return len(edges)

    # ------------------------------------------------------------ integrity
    def _count_components(self):
        """Return the number of connected components in the graph."""
        seen = set()
        count = 0
        for start in self.graph.nodes():
            if start in seen:
                continue
            count += 1
            seen.add(start)
            queue = deque([start])
            while queue:
                node = queue.popleft()
                for edge in self.graph.adj(node):
                    nxt = edge.other(node)
                    if nxt not in seen:
                        seen.add(nxt)
                        queue.append(nxt)
        return count

    def check_integrity(self):
        """Run data integrity checks.

        Checks performed:
            - coverage of main lines and representative stations
            - connection integrity (valid endpoints, duplicate-free, connected graph,
              declared lines have connections)
            - distance accuracy (positive, plausible magnitude)

        Returns:
            list of (level, message) tuples, where level is "ERROR" or "WARNING".
        """
        issues = [("ERROR", msg) for msg in self.load_issues]

        present_lines = set(self.line_names())
        for line in REQUIRED_MAIN_LINES:
            if line not in present_lines:
                issues.append(("WARNING", f"main line '{line}' has no stations in the data"))
        for line, reps in REPRESENTATIVE_STATIONS.items():
            if line not in present_lines:
                continue
            for rep in reps:
                if not self.has_station(rep):
                    issues.append(("WARNING", f"representative station '{rep}' of {line} is missing"))

        edge_lines = {num: set() for num in self.graph.nodes()}
        for edge in self.graph.edges():
            edge_lines[edge.source].add(edge.line)
            edge_lines[edge.dest].add(edge.line)
            if not isinstance(edge.distance, (int, float)) or edge.distance <= 0:
                issues.append(("ERROR", f"non-positive distance {edge.distance!r} on {self._edge_label(edge)}"))
            elif edge.distance > MAX_REASONABLE_DISTANCE_M:
                issues.append(("WARNING", f"suspicious distance {edge.distance} m on {self._edge_label(edge)}"))
            if not self.has_station(self.name_of(edge.source)) or not self.has_station(self.name_of(edge.dest)):
                issues.append(("ERROR", f"connection references unknown station on {self._edge_label(edge)}"))

        for name in self.station_names():
            num = self._name_to_num[name]
            if not self.graph.adj(num):
                issues.append(("WARNING", f"station '{name}' has no connections"))
                continue
            for line in self.graph.station_lines.get(name, []):
                if line not in edge_lines.get(num, set()):
                    issues.append(("WARNING", f"station '{name}' declares line '{line}' but has no connection on it"))

        components = self._count_components() if self.graph.num_nodes else 0
        if components > 1:
            issues.append(("WARNING", f"network has {components} disconnected components"))
        return issues

    def _edge_label(self, edge):
        """Human-readable description of an edge for messages."""
        return f"{self.name_of(edge.source)} - {self.name_of(edge.dest)} ({edge.line})"
