"""Subway network model: station numbering, graph construction and data management.

This module converts the raw dataset into a weighted graph, provides station name
standardization, supports data updates (adding lines, modifying stations, updating
distances) and performs data integrity checks.
"""
import copy
from collections import deque

from models import Edge, Graph

# Main lines that must be covered by the dataset (PRD section 4.1).
REQUIRED_LINES = (
    "Line 1", "Line 2", "Line 4", "Line 5", "Line 6", "Line 8", "Line 10",
    "Line 13", "Line 14", "Line 15", "Changping Line", "Yizhuang Line",
    "Fangshan Line", "Airport Line",
)

# Distances above this threshold (meters) between adjacent stations are considered suspicious.
MAX_REASONABLE_DISTANCE_M = 10000


class StationNotFoundError(LookupError):
    """Raised when a station name cannot be matched to an official station."""

    def __init__(self, name):
        super().__init__(name)
        self.name = name


class NetworkUpdateError(ValueError):
    """Raised when a data update request is invalid."""


class SubwayNetwork:
    """In-memory subway network built from the dataset dictionary.

    Attributes:
        station_to_number: dict mapping station name to station number.
        number_to_station: list mapping station number to station name.
        graph: Graph instance with station numbers as vertices.
        station_lines: dict mapping station name to its declared lines.
        line_names: ordered list of all line names.
        line_stations: dict mapping line name to ordered list of its station names.
    """

    def __init__(self, data):
        self._data = copy.deepcopy(data)
        self._build()

    # ------------------------------------------------------------------
    # Construction
    # ------------------------------------------------------------------
    def _build(self):
        """(Re)build all derived structures from ``self._data``."""
        data = self._data
        self.station_to_number = {}
        self.number_to_station = []
        self.line_names = []
        self.line_stations = {}
        self._connected_lines = {}
        self.graph = Graph()

        stations = data.get("stations", [])
        connections = data.get("connections", [])

        # Assign numbers: declared stations first, then any stations only seen in connections.
        for station in stations:
            self._register(station["name"])
        for conn in connections:
            self._register(conn["source"])
            self._register(conn["dest"])

        # Declared lines per station (union of duplicates).
        declared = {}
        for station in stations:
            bucket = declared.setdefault(station["name"], [])
            for line in station.get("lines", []):
                if line not in bucket:
                    bucket.append(line)
        for name in self.number_to_station:
            self.graph.set_station_lines(name, declared.get(name, []))
            self.graph.add_vertex(self.station_to_number[name])

        # Ordered unique line names.
        for station in stations:
            for line in station.get("lines", []):
                if line not in self.line_names:
                    self.line_names.append(line)
        for conn in connections:
            if conn["line"] not in self.line_names:
                self.line_names.append(conn["line"])

        # Stations per line and lines touching each station (from connections).
        for conn in connections:
            line = conn["line"]
            members = self.line_stations.setdefault(line, [])
            for name in (conn["source"], conn["dest"]):
                if name not in members:
                    members.append(name)
                self._connected_lines.setdefault(name, set()).add(line)

        # Edges.
        for conn in connections:
            src = self.station_to_number[conn["source"]]
            dst = self.station_to_number[conn["dest"]]
            self.graph.add_edge(Edge(src, dst, int(conn["distance"]), conn["line"]))

        self.station_lines = self.graph.station_lines
        self._folded = {name.casefold(): name for name in self.station_to_number}

    def _register(self, name):
        """Assign a number to a station name if it has none yet."""
        if name not in self.station_to_number:
            self.station_to_number[name] = len(self.number_to_station)
            self.number_to_station.append(name)

    # ------------------------------------------------------------------
    # Lookup helpers
    # ------------------------------------------------------------------
    def standardize_name(self, name):
        """Return the official station name matching ``name``, or None.

        Matching is exact first, then case-insensitive, after stripping whitespace.
        """
        if name is None:
            return None
        cleaned = name.strip()
        if cleaned in self.station_to_number:
            return cleaned
        return self._folded.get(cleaned.casefold())

    def resolve_station(self, name):
        """Return ``(official_name, station_number)`` for ``name``.

        Raises:
            StationNotFoundError: If the station does not exist.
        """
        std = self.standardize_name(name)
        if std is None:
            raise StationNotFoundError(name)
        return std, self.station_to_number[std]

    def station_name(self, number):
        """Return the station name for a station number."""
        return self.number_to_station[number]

    def lines_of(self, station_name):
        """Return the declared lines of a station."""
        std = self.standardize_name(station_name)
        if std is None:
            raise StationNotFoundError(station_name)
        return list(self.graph.station_lines.get(std, []))

    def stations_on_line(self, line):
        """Return the ordered list of stations served by ``line``."""
        return list(self.line_stations.get(line, []))

    def list_stations(self):
        """Return a sorted list of all station names."""
        return sorted(self.station_to_number)

    def to_data(self):
        """Return a deep copy of the underlying dataset dictionary."""
        return copy.deepcopy(self._data)

    # ------------------------------------------------------------------
    # Data management
    # ------------------------------------------------------------------
    def _station_entry(self, name):
        """Return the station entry dict for ``name``, creating it if needed."""
        for station in self._data["stations"]:
            if station["name"] == name:
                return station
        entry = {"name": name, "lines": []}
        self._data["stations"].append(entry)
        return entry

    def add_line(self, line_name, station_names, distances):
        """Add a new line connecting consecutive stations.

        Args:
            line_name: Name of the new line.
            station_names: Ordered list of station names on the line (at least 2).
            distances: Distances in meters between consecutive stations
                (length must be ``len(station_names) - 1``).

        Raises:
            NetworkUpdateError: If the request is invalid.
        """
        line_name = (line_name or "").strip()
        if not line_name:
            raise NetworkUpdateError("Line name must not be empty")
        if line_name in self.line_names:
            raise NetworkUpdateError(f"Line '{line_name}' already exists")
        if len(station_names) < 2:
            raise NetworkUpdateError("A line needs at least two stations")
        if len(distances) != len(station_names) - 1:
            raise NetworkUpdateError("Number of distances must be one less than number of stations")
        for distance in distances:
            if isinstance(distance, bool) or not isinstance(distance, int) or distance <= 0:
                raise NetworkUpdateError("Distances must be positive integers (meters)")

        names = [self.standardize_name(n) or n.strip() for n in station_names]
        if len(set(names)) != len(names):
            raise NetworkUpdateError("Station names on a line must be unique")

        for name in names:
            entry = self._station_entry(name)
            if line_name not in entry["lines"]:
                entry["lines"].append(line_name)

        for index, distance in enumerate(distances):
            self._data["connections"].append({
                "source": names[index],
                "dest": names[index + 1],
                "distance": distance,
                "line": line_name,
            })
        self._build()

    def modify_station(self, old_name, new_name=None, lines=None):
        """Rename a station and/or replace its line list.

        Raises:
            StationNotFoundError: If ``old_name`` does not exist.
            NetworkUpdateError: If the new name is invalid or already taken.
        """
        std = self.standardize_name(old_name)
        if std is None:
            raise StationNotFoundError(old_name)

        if new_name is not None:
            new_name = new_name.strip()
            if not new_name:
                raise NetworkUpdateError("New station name must not be empty")
            if new_name != std and self.standardize_name(new_name) is not None:
                raise NetworkUpdateError(f"Station '{new_name}' already exists")
            for station in self._data["stations"]:
                if station["name"] == std:
                    station["name"] = new_name
            for conn in self._data["connections"]:
                if conn["source"] == std:
                    conn["source"] = new_name
                if conn["dest"] == std:
                    conn["dest"] = new_name
            std = new_name

        if lines is not None:
            entry = self._station_entry(std)
            entry["lines"] = list(dict.fromkeys(lines))

        self._build()

    def update_distance(self, source, dest, distance, line=None):
        """Update the distance of connection(s) between two stations.

        Args:
            source: One station name.
            dest: The other station name.
            distance: New distance in meters (positive integer).
            line: Optional line restricting which connection(s) are updated.

        Returns:
            int: Number of connections updated.

        Raises:
            NetworkUpdateError: If the distance is invalid or no connection matches.
            StationNotFoundError: If a station does not exist.
        """
        if isinstance(distance, bool) or not isinstance(distance, int) or distance <= 0:
            raise NetworkUpdateError("Distance must be a positive integer (meters)")
        src = self.standardize_name(source)
        dst = self.standardize_name(dest)
        if src is None:
            raise StationNotFoundError(source)
        if dst is None:
            raise StationNotFoundError(dest)

        count = 0
        for conn in self._data["connections"]:
            same_pair = {conn["source"], conn["dest"]} == {src, dst}
            if same_pair and (line is None or conn["line"] == line):
                conn["distance"] = distance
                count += 1
        if count == 0:
            raise NetworkUpdateError(f"No connection found between '{src}' and '{dst}'")
        self._build()
        return count

    # ------------------------------------------------------------------
    # Integrity checks
    # ------------------------------------------------------------------
    def check_integrity(self):
        """Run data integrity checks.

        Returns:
            list[str]: Human-readable issues. An empty list means the data passed.
        """
        issues = []
        stations = self._data.get("stations", [])
        connections = self._data.get("connections", [])
        declared = {station["name"] for station in stations}

        # 1. Coverage of main lines.
        for line in REQUIRED_LINES:
            if line not in self.line_names:
                issues.append(f"Coverage: main line '{line}' is missing from the dataset")
            elif len(self.line_stations.get(line, [])) < 2:
                issues.append(f"Coverage: main line '{line}' has fewer than two stations")

        # 2. Connection relationships.
        seen_pairs = set()
        for index, conn in enumerate(connections):
            src, dst, line = conn["source"], conn["dest"], conn["line"]
            label = f"Connection #{index} ({src} - {dst}, {line})"
            if src not in declared:
                issues.append(f"{label}: source station is not declared in the station list")
            if dst not in declared:
                issues.append(f"{label}: destination station is not declared in the station list")
            if src == dst:
                issues.append(f"{label}: connects a station to itself")
            key = (frozenset((src, dst)), line)
            if key in seen_pairs:
                issues.append(f"{label}: duplicate connection")
            seen_pairs.add(key)

        for name, lines in self.graph.station_lines.items():
            for line in lines:
                if line not in self._connected_lines.get(name, set()):
                    issues.append(
                        f"Connectivity: station '{name}' declares line '{line}' "
                        f"but no connection on that line touches it")

        # Connectivity of the whole network.
        graph = self.graph
        visited = set()
        components = 0
        for start in graph.vertices():
            if start in visited:
                continue
            components += 1
            visited.add(start)
            queue = deque([start])
            while queue:
                current = queue.popleft()
                for edge in graph.adjacent(current):
                    nxt = edge.other(current)
                    if nxt not in visited:
                        visited.add(nxt)
                        queue.append(nxt)
        if components > 1:
            issues.append(f"Connectivity: network has {components} disconnected components")

        # 3. Distance accuracy.
        for index, conn in enumerate(connections):
            distance = conn["distance"]
            label = f"Connection #{index} ({conn['source']} - {conn['dest']}, {conn['line']})"
            if isinstance(distance, bool) or not isinstance(distance, (int, float)):
                issues.append(f"Distance: {label} has a non-numeric distance")
            elif distance <= 0:
                issues.append(f"Distance: {label} has non-positive distance {distance}")
            elif distance > MAX_REASONABLE_DISTANCE_M:
                issues.append(
                    f"Distance: {label} has suspicious distance {distance} m "
                    f"(above {MAX_REASONABLE_DISTANCE_M} m)")
        return issues
