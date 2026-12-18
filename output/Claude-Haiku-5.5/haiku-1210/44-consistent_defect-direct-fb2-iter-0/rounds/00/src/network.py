"""Subway network model: builds the graph from the dataset and manages its data.

Responsibilities:
    * map official station names to integer station numbers,
    * build the weighted directed graph (with bidirectional completion of
      connections that are listed in only one direction),
    * resolve user-entered station names (standardization / nearest match),
    * data update operations (add line, modify station, update distance),
    * data integrity checks.
"""

import difflib
import re

from data_loader import load_subway_data
from errors import DataError, StationNotFoundError
from models import Edge, Graph

# Main lines that must be represented in the dataset.
REQUIRED_MAIN_LINES = (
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

# Distances above this value (meters) are reported as suspicious by integrity checks.
MAX_REASONABLE_DISTANCE_M = 5000

# Minimum similarity ratio for accepting an unknown name as the "nearest" station.
NEAREST_MATCH_CUTOFF = 0.4


def _normalize(name):
    """Normalize a station name for loose comparison (case, spaces, dashes, underscores)."""
    return re.sub(r"[\s_\-]+", "", name).lower()


class SubwayNetwork:
    """Subway network built from the dataset.

    Attributes:
        graph: The weighted directed Graph.
        station_to_number: dict official station name -> station number.
        number_to_station: dict station number -> official station name.
        line_stations: dict line name -> ordered list of station names.
    """

    def __init__(self, data=None, data_path=None):
        """Build the network.

        Args:
            data: Optional already-loaded dataset dict. If None it is loaded from file.
            data_path: Optional path of a dataset file to load when data is None.
        """
        if data is None:
            data = load_subway_data(data_path) if data_path else load_subway_data()
        self.graph = Graph()
        self.station_to_number = {}
        self.number_to_station = {}
        self.line_stations = {}
        # Index of directed connections: (source name, dest name, line) -> Edge
        self._edges = {}
        self._next_number = 0
        try:
            self._build(data)
        except (KeyError, TypeError) as exc:
            raise DataError(f"Malformed subway dataset: {exc}") from exc

    # ------------------------------------------------------------------
    # Construction helpers
    # ------------------------------------------------------------------
    def _build(self, data):
        """Populate stations, lines and edges from the dataset."""
        for entry in data["stations"]:
            name = str(entry["name"]).strip()
            self._ensure_station(name)
            for line in entry.get("lines", []):
                self._add_station_line(name, str(line).strip())

        listed = []
        for conn in data["connections"]:
            src = str(conn["source"]).strip()
            dst = str(conn["dest"]).strip()
            line = str(conn["line"]).strip()
            distance = self._validate_distance(conn["distance"])
            self._ensure_station(src)
            self._ensure_station(dst)
            self._add_station_line(src, line)
            self._add_station_line(dst, line)
            key = (src, dst, line)
            if key in self._edges:
                continue  # duplicate listing of the same directed connection
            self._store_edge(src, dst, distance, line)
            listed.append(key)

        # Connections are physical track segments. If the opposite direction is
        # not listed explicitly, mirror it so that passengers can travel both ways.
        # Explicitly listed directions are always kept exactly as given.
        for src, dst, line in listed:
            if (dst, src, line) not in self._edges:
                self._store_edge(dst, src, self._edges[(src, dst, line)].distance, line)

        for name in self.station_to_number:
            self.graph.set_station_lines(name, self.graph.get_station_lines(name))

    @staticmethod
    def _validate_distance(value):
        """Validate a distance value (meters) and return it as an int."""
        if isinstance(value, bool) or not isinstance(value, (int, float)) or value <= 0:
            raise DataError(f"Invalid distance value: {value!r}")
        return int(value)

    def _ensure_station(self, name):
        """Create the station node if it does not exist; return its number."""
        if not name:
            raise DataError("Station name must not be empty")
        if name not in self.station_to_number:
            number = self._next_number
            self._next_number += 1
            self.station_to_number[name] = number
            self.number_to_station[number] = name
            self.graph.add_node(number)
        return self.station_to_number[name]

    def _add_station_line(self, name, line):
        """Record that a station belongs to a line (both directions of the mapping)."""
        lines = self.graph.station_lines.setdefault(name, [])
        if line not in lines:
            lines.append(line)
        stations = self.line_stations.setdefault(line, [])
        if name not in stations:
            stations.append(name)

    def _store_edge(self, src, dst, distance, line):
        """Create a directed edge between two named stations and index it."""
        edge = Edge(self.station_to_number[src], self.station_to_number[dst], distance, line)
        self.graph.add_edge(edge)
        self._edges[(src, dst, line)] = edge

    def _rebuild_index(self):
        """Rebuild the name-based connection index from the graph."""
        self._edges = {
            (self.number_to_station[e.source], self.number_to_station[e.dest], e.line): e
            for e in self.graph.edges()
        }

    # ------------------------------------------------------------------
    # Lookup helpers
    # ------------------------------------------------------------------
    def has_station(self, name):
        """Return True if the exact official station name exists."""
        return name in self.station_to_number

    def station_number(self, name):
        """Return the station number of an official station name."""
        if name not in self.station_to_number:
            raise StationNotFoundError(f"Station '{name}' does not exist")
        return self.station_to_number[name]

    def station_name(self, number):
        """Return the official station name for a station number."""
        return self.number_to_station[number]

    def station_names(self):
        """Return all official station names."""
        return list(self.station_to_number.keys())

    def line_names(self):
        """Return all line names, sorted alphabetically."""
        return sorted(self.line_stations.keys())

    def stations_on_line(self, line):
        """Return the ordered list of stations on a line."""
        return list(self.line_stations.get(line, []))

    def resolve_station(self, name):
        """Standardize a user-entered station name.

        Resolution order:
            1. exact official name,
            2. loose match ignoring case, spaces, dashes and underscores,
            3. nearest name by similarity (accepted if similarity is high enough).

        Returns:
            tuple[str, bool]: (official station name, True if matched exactly/loosely,
            False if matched to the nearest station).

        Raises:
            StationNotFoundError: If no reasonable match exists.
        """
        if name is None:
            raise StationNotFoundError("Station name is empty")
        raw = str(name).strip()
        if not raw:
            raise StationNotFoundError("Station name is empty")
        if raw in self.station_to_number:
            return raw, True
        normalized = _normalize(raw)
        for official in self.station_to_number:
            if _normalize(official) == normalized:
                return official, True
        matches = difflib.get_close_matches(
            raw, self.station_names(), n=1, cutoff=NEAREST_MATCH_CUTOFF
        )
        if not matches:
            raise StationNotFoundError(f"Station '{raw}' does not exist")
        return matches[0], False

    # ------------------------------------------------------------------
    # Data update operations
    # ------------------------------------------------------------------
    def add_line(self, line_name, station_names, distances):
        """Add a new line as an ordered sequence of stations.

        Args:
            line_name: Name of the new line (must not already exist).
            station_names: Ordered list of station names (at least two).
            distances: List of distances in meters between consecutive stations.

        Raises:
            DataError: If the input is invalid.
        """
        line_name = str(line_name).strip()
        if not line_name:
            raise DataError("Line name must not be empty")
        if line_name in self.line_stations:
            raise DataError(f"Line '{line_name}' already exists")
        names = [str(s).strip() for s in station_names]
        if len(names) < 2:
            raise DataError("A line needs at least two stations")
        if len(set(names)) != len(names):
            raise DataError("A line cannot contain duplicate stations")
        if len(distances) != len(names) - 1:
            raise DataError("Number of distances must equal number of stations minus one")
        dists = [self._validate_distance(d) for d in distances]

        for name in names:
            self._ensure_station(name)
            self._add_station_line(name, line_name)
        for (a, b), dist in zip(zip(names, names[1:]), dists):
            self._store_edge(a, b, dist, line_name)
            self._store_edge(b, a, dist, line_name)

    def update_station(self, name, lines=None, new_name=None):
        """Modify a station's line affiliation and/or rename it.

        Args:
            name: Existing official station name.
            lines: Optional new list of line names for the station.
            new_name: Optional new official name.

        Raises:
            StationNotFoundError: If the station does not exist.
            DataError: If the new name is already taken.
        """
        if not self.has_station(name):
            raise StationNotFoundError(f"Station '{name}' does not exist")

        if lines is not None:
            new_lines = [str(l).strip() for l in lines if str(l).strip()]
            for line in self.graph.get_station_lines(name):
                if line not in new_lines and name in self.line_stations.get(line, []):
                    self.line_stations[line].remove(name)
            self.graph.set_station_lines(name, [])
            for line in new_lines:
                self._add_station_line(name, line)
            self.graph.set_station_lines(name, new_lines)

        if new_name and new_name.strip() and new_name.strip() != name:
            new_name = new_name.strip()
            if self.has_station(new_name):
                raise DataError(f"Station '{new_name}' already exists")
            number = self.station_to_number.pop(name)
            self.station_to_number[new_name] = number
            self.number_to_station[number] = new_name
            self.graph.station_lines[new_name] = self.graph.station_lines.pop(name, [])
            for stations in self.line_stations.values():
                for index, station in enumerate(stations):
                    if station == name:
                        stations[index] = new_name
            self._rebuild_index()

    def update_distance(self, origin, dest, distance, line=None):
        """Update the distance between two adjacent stations (both directions).

        Args:
            origin: Official name of one station.
            dest: Official name of the adjacent station.
            distance: New distance in meters.
            line: Optional line restriction; if None all connections between the stations are updated.

        Returns:
            int: Number of directed connections updated.

        Raises:
            StationNotFoundError: If a station does not exist.
            DataError: If no matching connection exists or the distance is invalid.
        """
        value = self._validate_distance(distance)
        if not self.has_station(origin):
            raise StationNotFoundError(f"Station '{origin}' does not exist")
        if not self.has_station(dest):
            raise StationNotFoundError(f"Station '{dest}' does not exist")
        updated = 0
        for (a, b, l), edge in self._edges.items():
            if (a, b) in ((origin, dest), (dest, origin)) and (line is None or l == line):
                edge.set_distance(value)
                updated += 1
        if updated == 0:
            raise DataError(f"No connection found between '{origin}' and '{dest}'")
        return updated

    # ------------------------------------------------------------------
    # Integrity checks
    # ------------------------------------------------------------------
    def check_integrity(self):
        """Run data integrity checks.

        Returns:
            dict: {"coverage": [...], "connections": [...], "distances": [...]}
            where each list contains human-readable issue descriptions (empty if OK).
        """
        report = {"coverage": [], "connections": [], "distances": []}

        # Coverage: main lines and station line affiliations.
        for line in REQUIRED_MAIN_LINES:
            stations = self.line_stations.get(line, [])
            if not stations:
                report["coverage"].append(f"main line '{line}' is missing from the dataset")
            elif len(stations) < 2:
                report["coverage"].append(
                    f"main line '{line}' has only {len(stations)} station(s)"
                )
        for name in self.station_to_number:
            if not self.graph.get_station_lines(name):
                report["coverage"].append(f"station '{name}' has no line affiliation")

        # Connections: every station connected, reverse connections present, lines consistent.
        connected = set()
        for edge in self.graph.edges():
            connected.add(edge.source)
            connected.add(edge.dest)
        for name, number in self.station_to_number.items():
            if number not in connected:
                report["connections"].append(f"station '{name}' has no connections")
        for (a, b, l), edge in self._edges.items():
            if (b, a, l) not in self._edges:
                report["connections"].append(f"no reverse connection '{b}' -> '{a}' on '{l}'")
            if l not in self.graph.get_station_lines(a) or l not in self.graph.get_station_lines(b):
                report["connections"].append(
                    f"line '{l}' is not listed for '{a}' or '{b}'"
                )

            # Distances: positive, plausible, symmetric.
            if edge.distance <= 0:
                report["distances"].append(f"non-positive distance on '{a}' -> '{b}' ({l})")
            elif edge.distance > MAX_REASONABLE_DISTANCE_M:
                report["distances"].append(
                    f"distance '{a}' -> '{b}' ({l}) = {edge.distance} m exceeds plausible limit"
                )
            reverse = self._edges.get((b, a, l))
            if reverse is not None and reverse.distance != edge.distance:
                report["distances"].append(
                    f"asymmetric distance between '{a}' and '{b}' on '{l}'"
                )
        return report
