"""Subway network model: station mapping, graph construction, data management.

The network is built from the dataset returned by ``data_loader``. Station
numbers are assigned here (not by ``Graph``) in the order stations first
appear in the data. The graph is rebuilt after every data update.

Connections in the dataset describe physical track segments, which are
bidirectional in operation. When a connection has no listed reverse
direction on the same line, the reverse record is generated here so the
network model reflects bidirectional service. Graph and ShortestPath still
treat every edge as directed.
"""

import difflib
import re
from collections import namedtuple

from data_loader import DATA_FILE_PATH, load_subway_data, DataLoadError
from models import Edge, Graph

# Main lines that the integrity check expects to find in the data.
MAIN_LINES = (
    "Line 1", "Line 2", "Line 4", "Line 5", "Line 6", "Line 8", "Line 10",
    "Line 13", "Line 14", "Line 15", "Changping Line", "Yizhuang Line",
    "Fangshan Line", "Airport Line",
)
MAX_NORMAL_SEGMENT_M = 5000
MATCH_CUTOFF = 0.6

ResolvedStation = namedtuple("ResolvedStation", ["name", "match_type"])


class UnknownStationError(ValueError):
    """Raised when a station name cannot be resolved."""


def normalize_station_name(name):
    """Return a canonical lookup key for a station name.

    The key is lower-case, without a trailing 'station' word, and without
    whitespace, hyphens, underscores, apostrophes and dots.
    """
    text = str(name).strip().lower()
    text = re.sub(r"\s+station$", "", text)
    text = re.sub(r"[\s\-_'`\u2019\.\u00b7]+", "", text)
    return text


def _connection_record(source, dest, distance, line):
    return {"source": source, "dest": dest, "distance": distance, "line": line}


class SubwayNetwork:
    """Beijing Subway network with station mapping and a weighted directed graph.

    Attributes:
        station_to_number: Mapping official station name -> station number.
        number_to_station: Mapping station number -> official station name.
        graph: The Graph instance built from the data.
    """

    def __init__(self, data=None, data_path=DATA_FILE_PATH):
        if data is None:
            data = load_subway_data(data_path)
        self._station_lines = {}   # name -> ordered list of unique lines
        self._connections = []     # list of connection records (dicts)
        self.station_to_number = {}
        self.number_to_station = {}
        self.graph = Graph()
        self._name_index = {}      # normalized name -> official name
        self._load(data)
        self._rebuild()

    # ------------------------------------------------------------------
    # Loading and internal helpers
    # ------------------------------------------------------------------
    def _ensure_station(self, name, line=None):
        lines = self._station_lines.setdefault(name, [])
        if line and line not in lines:
            lines.append(line)

    def _has_connection(self, source, dest, line):
        return any(
            c["source"] == source and c["dest"] == dest and c["line"] == line
            for c in self._connections
        )

    def _load(self, data):
        for record in data.get("stations", []):
            name = str(record["name"]).strip()
            if not name:
                continue
            self._ensure_station(name)
            for line in record.get("lines", []):
                self._ensure_station(name, str(line).strip())

        for record in data.get("connections", []):
            source = str(record["source"]).strip()
            dest = str(record["dest"]).strip()
            line = str(record["line"]).strip()
            try:
                distance = int(record["distance"])
            except (TypeError, ValueError) as exc:
                raise DataLoadError(f"Invalid distance in connection {source}->{dest}") from exc
            if distance < 0:
                raise DataLoadError(f"Negative distance in connection {source}->{dest}")
            self._ensure_station(source, line)
            self._ensure_station(dest, line)
            self._connections.append(_connection_record(source, dest, distance, line))

        # Ensure bidirectional service: add the reverse direction of any
        # connection whose opposite direction is not listed on the same line.
        originals = list(self._connections)
        for conn in originals:
            if not self._has_connection(conn["dest"], conn["source"], conn["line"]):
                self._connections.append(
                    _connection_record(conn["dest"], conn["source"], conn["distance"], conn["line"])
                )

    def _rebuild(self):
        """Rebuild station numbers, the graph and the name index from raw data."""
        self.station_to_number = {}
        self.number_to_station = {}
        for number, name in enumerate(self._station_lines):
            self.station_to_number[name] = number
            self.number_to_station[number] = name

        graph = Graph()
        for name, lines in self._station_lines.items():
            graph.set_station_lines(name, lines)
            graph.add_vertex(self.station_to_number[name])
        for conn in self._connections:
            graph.add_edge(Edge(
                self.station_to_number[conn["source"]],
                self.station_to_number[conn["dest"]],
                conn["distance"],
                conn["line"],
            ))
        self.graph = graph

        self._name_index = {}
        for name in self._station_lines:
            self._name_index.setdefault(normalize_station_name(name), name)

    # ------------------------------------------------------------------
    # Queries
    # ------------------------------------------------------------------
    def resolve_station(self, raw_name, role="Station"):
        """Resolve user input to an official station name.

        Resolution order: exact match, normalized match, nearest match
        (difflib, cutoff MATCH_CUTOFF).

        Args:
            raw_name: Name typed by the user.
            role: Label used in error messages, e.g. "Starting station".

        Returns:
            ResolvedStation(name, match_type) where match_type is one of
            "exact", "normalized", "nearest".

        Raises:
            UnknownStationError: If no station matches.
        """
        raw = "" if raw_name is None else str(raw_name).strip()
        if not raw:
            raise UnknownStationError(f"{role} name cannot be empty")
        if raw in self.station_to_number:
            return ResolvedStation(raw, "exact")
        key = normalize_station_name(raw)
        if key in self._name_index:
            return ResolvedStation(self._name_index[key], "normalized")
        candidates = difflib.get_close_matches(key, list(self._name_index), n=1, cutoff=MATCH_CUTOFF)
        if candidates:
            return ResolvedStation(self._name_index[candidates[0]], "nearest")
        raise UnknownStationError(f"{role} '{raw}' does not exist, please check the station name")

    def station_number(self, name):
        """Return the station number of an official station name."""
        if name not in self.station_to_number:
            raise UnknownStationError(f"Station '{name}' does not exist")
        return self.station_to_number[name]

    def station_name(self, number):
        """Return the official station name of a station number."""
        return self.number_to_station[number]

    def station_names(self):
        """Return all official station names."""
        return list(self.station_to_number.keys())

    def station_lines(self, name):
        """Return the lines serving a station."""
        if name not in self._station_lines:
            raise UnknownStationError(f"Station '{name}' does not exist")
        return list(self._station_lines[name])

    def all_lines(self):
        """Return a sorted list of all line names."""
        lines = set()
        for station_lines in self._station_lines.values():
            lines.update(station_lines)
        for conn in self._connections:
            lines.add(conn["line"])
        return sorted(lines)

    def find_line(self, text):
        """Return the canonical line name matching user input, or None.

        Accepts exact, case-insensitive and bare-number ("1" -> "Line 1") input.
        """
        cleaned = str(text).strip()
        lines = self.all_lines()
        if cleaned in lines:
            return cleaned
        folded = {line.casefold(): line for line in lines}
        if cleaned.casefold() in folded:
            return folded[cleaned.casefold()]
        if cleaned.isdigit() and f"line {cleaned}" in folded:
            return folded[f"line {cleaned}"]
        return None

    def line_stations(self, line):
        """Return the station names served by a line."""
        return [name for name, lines in self._station_lines.items() if line in lines]

    def connection_count(self):
        """Return the number of connection records (including generated reverses)."""
        return len(self._connections)

    # ------------------------------------------------------------------
    # Data update mechanisms
    # ------------------------------------------------------------------
    def add_line(self, line_name, station_names, distances_m, bidirectional=False):
        """Add a new line as an ordered sequence of stations.

        Args:
            line_name: Name of the new line (must not exist yet).
            station_names: Ordered station names along the line.
            distances_m: Distance in meters between consecutive stations
                (length = len(station_names) - 1).
            bidirectional: If True, also add the reverse direction of each segment.

        Returns:
            Number of connection records added.

        Raises:
            ValueError: On invalid input.
        """
        line = str(line_name).strip()
        if not line:
            raise ValueError("Line name cannot be empty")
        if line in self.all_lines():
            raise ValueError(f"Line '{line}' already exists")
        names = [str(s).strip() for s in station_names]
        if len(names) < 2:
            raise ValueError("A line needs at least two stations")
        if len(distances_m) != len(names) - 1:
            raise ValueError("Number of distances must be one less than the number of stations")
        distances = []
        for value in distances_m:
            distance = int(value)
            if distance <= 0:
                raise ValueError("Segment distances must be positive")
            distances.append(distance)
        for index in range(len(names) - 1):
            if names[index] == names[index + 1]:
                raise ValueError("Consecutive stations must be different")

        added = 0
        for index, distance in enumerate(distances):
            source, dest = names[index], names[index + 1]
            self._ensure_station(source, line)
            self._ensure_station(dest, line)
            self._connections.append(_connection_record(source, dest, distance, line))
            added += 1
            if bidirectional:
                self._connections.append(_connection_record(dest, source, distance, line))
                added += 1
        self._rebuild()
        return added

    def modify_station(self, old_name, new_name=None, lines=None):
        """Rename a station and/or replace its line membership.

        Returns:
            The official name of the station after modification.

        Raises:
            UnknownStationError: If the station does not exist.
            ValueError: If the new name is already used.
        """
        if old_name not in self._station_lines:
            raise UnknownStationError(f"Station '{old_name}' does not exist")
        target = old_name
        if new_name is not None and str(new_name).strip() and str(new_name).strip() != old_name:
            renamed = str(new_name).strip()
            if renamed in self._station_lines:
                raise ValueError(f"Station '{renamed}' already exists")
            self._station_lines = {
                (renamed if key == old_name else key): value
                for key, value in self._station_lines.items()
            }
            for conn in self._connections:
                if conn["source"] == old_name:
                    conn["source"] = renamed
                if conn["dest"] == old_name:
                    conn["dest"] = renamed
            target = renamed
        if lines is not None:
            unique = []
            for line in lines:
                text = str(line).strip()
                if text and text not in unique:
                    unique.append(text)
            self._station_lines[target] = unique
        self._rebuild()
        return target

    def update_distance(self, source, dest, distance_m, line=None):
        """Update the distance of existing connection(s).

        Returns:
            Number of connection records updated.

        Raises:
            ValueError: If the distance is not positive or no connection matches.
        """
        distance = int(distance_m)
        if distance <= 0:
            raise ValueError("Distance must be positive")
        count = 0
        for conn in self._connections:
            if conn["source"] == source and conn["dest"] == dest and (line is None or conn["line"] == line):
                conn["distance"] = distance
                count += 1
        if count == 0:
            raise ValueError(f"No connection from '{source}' to '{dest}'")
        self._rebuild()
        return count

    # ------------------------------------------------------------------
    # Integrity check
    # ------------------------------------------------------------------
    def check_integrity(self):
        """Run data integrity checks.

        Returns:
            List of message strings prefixed with "ERROR:", "WARNING:" or "INFO:".
        """
        issues = []
        all_lines = set(self.all_lines())
        lines_with_connections = {conn["line"] for conn in self._connections}

        # Coverage of representative main lines.
        for line in MAIN_LINES:
            if line not in all_lines:
                issues.append(f"WARNING: main line '{line}' is not covered by the station data")
            elif line not in lines_with_connections:
                issues.append(f"ERROR: main line '{line}' has no connections")
            elif len(self.line_stations(line)) < 2:
                issues.append(f"ERROR: main line '{line}' has fewer than two stations")

        # Connection integrity and distance accuracy.
        keys = set()
        for conn in self._connections:
            keys.add((conn["source"], conn["dest"], conn["line"]))
        seen = set()
        for conn in self._connections:
            key = (conn["source"], conn["dest"], conn["line"])
            label = f"{conn['source']} -> {conn['dest']} ({conn['line']})"
            if key in seen:
                issues.append(f"WARNING: duplicate connection {label}")
            seen.add(key)
            if conn["source"] == conn["dest"]:
                issues.append(f"ERROR: self-loop connection {label}")
            if conn["distance"] <= 0:
                issues.append(f"ERROR: non-positive distance {conn['distance']} m for {label}")
            elif conn["distance"] > MAX_NORMAL_SEGMENT_M:
                issues.append(
                    f"WARNING: unusually long segment {conn['distance']} m for {label}"
                )
            if (conn["dest"], conn["source"], conn["line"]) not in keys:
                issues.append(f"INFO: one-way connection (no reverse direction) {label}")

        # Isolated stations.
        connected = set()
        for conn in self._connections:
            connected.add(conn["source"])
            connected.add(conn["dest"])
        for name in self._station_lines:
            if name not in connected:
                issues.append(f"WARNING: station '{name}' has no connections")

        issues.append(
            f"INFO: {len(self._station_lines)} stations, {len(self._connections)} connections, "
            f"{len(all_lines)} lines"
        )
        return issues
