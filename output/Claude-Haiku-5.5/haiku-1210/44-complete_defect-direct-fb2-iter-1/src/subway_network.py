"""Subway network model: data management, station lookup and integrity checks."""

import copy

from data_loader import DATA_FILE_PATH, load_subway_data
from errors import DataError, StationNotFoundError
from models import Edge, Graph

# Main lines that must be present in the dataset.
REQUIRED_LINES = (
    "Line 1", "Line 2", "Line 4", "Line 5", "Line 6", "Line 8", "Line 10",
    "Line 13", "Line 14", "Line 15", "Changping Line", "Yizhuang Line",
    "Fangshan Line", "Airport Line",
)
# Plausible bounds for inter-station distances in meters.
MIN_DISTANCE_M = 50
MAX_DISTANCE_M = 10000


def _normalize(name) -> str:
    """Normalize a station name for lenient matching (case and whitespace insensitive)."""
    return "".join(str(name).split()).casefold()


def _check_distance(value) -> int:
    """Validate a distance value and return it as a positive int."""
    if isinstance(value, bool):
        raise ValueError("distance must be an integer number of meters")
    try:
        distance = int(value)
    except (TypeError, ValueError) as exc:
        raise ValueError("distance must be an integer number of meters") from exc
    if distance <= 0:
        raise ValueError("distance must be positive")
    return distance


class SubwayNetwork:
    """Weighted graph model of the Beijing Subway network.

    The raw dataset is kept as the single source of truth. Every mutation
    updates the raw data and rebuilds the derived structures (station
    numbering, station-line map and graph).

    Attributes:
        station_to_number: dict mapping station name -> station number.
        number_to_station: dict mapping station number -> station name.
        graph: Graph instance with weighted undirected edges.
    """

    def __init__(self, data=None):
        if data is None:
            data = load_subway_data()
        if not isinstance(data, dict):
            raise DataError("Subway data must be a dictionary")
        self._data = {
            "stations": copy.deepcopy(data.get("stations", [])),
            "connections": copy.deepcopy(data.get("connections", [])),
        }
        self._rebuild()

    @classmethod
    def from_file(cls, path=DATA_FILE_PATH):
        """Create a network from the subway data file."""
        return cls(load_subway_data(path))

    # ------------------------------------------------------------------ #
    # Derived structure construction
    # ------------------------------------------------------------------ #
    def _rebuild(self):
        """Rebuild station numbering, station-line map and graph from raw data."""
        try:
            station_lines = {}
            for entry in self._data["stations"]:
                name = entry["name"]
                lines = station_lines.setdefault(name, [])
                for line in entry.get("lines", []):
                    if line not in lines:
                        lines.append(line)

            for conn in self._data["connections"]:
                for name in (conn["source"], conn["dest"]):
                    lines = station_lines.setdefault(name, [])
                    if conn["line"] not in lines:
                        lines.append(conn["line"])

            self._station_lines = station_lines
            self.station_to_number = {}
            self.number_to_station = {}
            self._normalized = {}
            self.graph = Graph()

            for number, name in enumerate(station_lines):
                self.station_to_number[name] = number
                self.number_to_station[number] = name
                self.graph.add_node(number)
                self.graph.set_station_lines(name, station_lines[name])
                self._normalized.setdefault(_normalize(name), name)

            for conn in self._data["connections"]:
                self.graph.add_edge(Edge(
                    self.station_to_number[conn["source"]],
                    self.station_to_number[conn["dest"]],
                    int(conn["distance"]),
                    conn["line"],
                ))
        except (KeyError, TypeError, ValueError) as exc:
            raise DataError(f"Malformed subway data: {exc}") from exc

    # ------------------------------------------------------------------ #
    # Lookup helpers
    # ------------------------------------------------------------------ #
    def station_names(self):
        """Return all station names sorted alphabetically."""
        return sorted(self.station_to_number)

    def has_station(self, name) -> bool:
        """Return True if the exact station name exists."""
        return name in self.station_to_number

    def standardize_station(self, name):
        """Map user input to the official station name.

        Matching is exact first, then case- and whitespace-insensitive.

        Returns:
            The official station name, or None if no station matches.
        """
        if name is None:
            return None
        if name in self.station_to_number:
            return name
        return self._normalized.get(_normalize(name))

    def get_station_number(self, name) -> int:
        """Return the station number for a station name.

        Raises:
            StationNotFoundError: If the station does not exist.
        """
        std = self.standardize_station(name)
        if std is None:
            raise StationNotFoundError(name)
        return self.station_to_number[std]

    def get_station_name(self, number) -> str:
        """Return the station name for a station number."""
        return self.number_to_station[number]

    def get_station_lines(self, name):
        """Return a copy of the list of lines serving a station."""
        std = self.standardize_station(name)
        if std is None:
            raise StationNotFoundError(name)
        return list(self._station_lines[std])

    def all_lines(self):
        """Return all line names in order of first appearance."""
        seen = []
        for lines in self._station_lines.values():
            for line in lines:
                if line not in seen:
                    seen.append(line)
        return seen

    def standardize_line(self, name):
        """Map user input to an official line name (case-insensitive), or None."""
        if name is None:
            return None
        target = str(name).strip().casefold()
        for line in self.all_lines():
            if line.casefold() == target:
                return line
        return None

    def line_stations(self, line):
        """Return the station names served by a line, in connection order."""
        names = []
        seen = set()
        for conn in self._data["connections"]:
            if conn["line"] != line:
                continue
            for name in (conn["source"], conn["dest"]):
                if name not in seen:
                    seen.add(name)
                    names.append(name)
        return names

    def transfer_stations(self):
        """Return names of stations served by two or more lines."""
        return [name for name, lines in self._station_lines.items() if len(lines) >= 2]

    def connections(self):
        """Return a copy of the raw connection records."""
        return [dict(conn) for conn in self._data["connections"]]

    def _reachable_from(self, start):
        """Return the set of station numbers reachable from `start`."""
        seen = {start}
        stack = [start]
        while stack:
            node = stack.pop()
            for edge in self.graph.adj(node):
                other = edge.other(node)
                if other not in seen:
                    seen.add(other)
                    stack.append(other)
        return seen

    # ------------------------------------------------------------------ #
    # Data update mechanisms
    # ------------------------------------------------------------------ #
    def add_line(self, line_name, station_names, distances):
        """Add a new line with an ordered station sequence.

        Args:
            line_name: Name of the new line.
            station_names: Ordered list of station names on the line. Unknown
                names create new stations; known names become (or remain) transfer
                stations.
            distances: Distances in meters between consecutive stations
                (length must be len(station_names) - 1).

        Raises:
            ValueError: If the input is inconsistent.
        """
        line_name = (line_name or "").strip()
        if not line_name:
            raise ValueError("line name must not be empty")
        if line_name in self.all_lines():
            raise ValueError(f"Line '{line_name}' already exists")

        names = [str(n).strip() for n in station_names]
        if len(names) < 2:
            raise ValueError("a line needs at least two stations")
        if any(not n for n in names):
            raise ValueError("station names must not be empty")
        if len({_normalize(n) for n in names}) != len(names):
            raise ValueError("a line cannot contain duplicate stations")
        if len(distances) != len(names) - 1:
            raise ValueError("distances must contain one value per consecutive station pair")
        clean_distances = [_check_distance(d) for d in distances]

        existing = set(self._station_lines)
        for name in names:
            if name not in existing:
                self._data["stations"].append({"name": name, "lines": [line_name]})
                existing.add(name)

        for i, distance in enumerate(clean_distances):
            self._data["connections"].append({
                "source": names[i],
                "dest": names[i + 1],
                "distance": distance,
                "line": line_name,
            })
        self._rebuild()

    def update_station(self, name, new_name=None, lines=None):
        """Modify a station's name and/or lines.

        Args:
            name: Existing exact station name.
            new_name: Optional new name (renames references in connections).
            lines: Optional new list of lines. Connection lines are always kept.

        Raises:
            ValueError: If the station does not exist or the new values are invalid.
        """
        if name not in self.station_to_number:
            raise ValueError(f"Station '{name}' does not exist")

        entries = [e for e in self._data["stations"] if e.get("name") == name]
        if not entries:
            entry = {"name": name, "lines": []}
            self._data["stations"].append(entry)
            entries = [entry]

        if lines is not None:
            clean = [str(line).strip() for line in lines if str(line).strip()]
            if not clean:
                raise ValueError("a station must keep at least one line")
            for entry in entries:
                entry["lines"] = list(dict.fromkeys(clean))

        if new_name is not None and new_name != name:
            new_name = str(new_name).strip()
            if not new_name:
                raise ValueError("new station name must not be empty")
            if new_name in self.station_to_number:
                raise ValueError(f"Station '{new_name}' already exists")
            for entry in entries:
                entry["name"] = new_name
            for conn in self._data["connections"]:
                if conn["source"] == name:
                    conn["source"] = new_name
                if conn["dest"] == name:
                    conn["dest"] = new_name
        self._rebuild()

    def update_distance(self, source, dest, distance, line=None):
        """Update the distance of the connection(s) between two adjacent stations.

        Args:
            source: One station name of the connection.
            dest: The other station name of the connection.
            distance: New distance in meters (positive integer).
            line: Optional line name to restrict which connection is updated.

        Raises:
            ValueError: If no matching connection exists or distance is invalid.
        """
        value = _check_distance(distance)
        matches = [
            conn for conn in self._data["connections"]
            if {conn["source"], conn["dest"]} == {source, dest}
            and (line is None or conn["line"] == line)
        ]
        if not matches:
            raise ValueError(f"No connection between '{source}' and '{dest}'")
        for conn in matches:
            conn["distance"] = value
        self._rebuild()

    # ------------------------------------------------------------------ #
    # Data integrity checks
    # ------------------------------------------------------------------ #
    def check_integrity(self, required_lines=REQUIRED_LINES):
        """Run data integrity checks on the dataset.

        Checks performed:
            - station data: duplicates, missing names and missing line information;
            - coverage: required main lines exist and have stations;
            - connections: endpoints exist, lines are consistent, no duplicates;
            - distances: integers within plausible bounds;
            - connectivity: every station is reachable from the rest of the network.

        Returns:
            A list of human-readable problem descriptions (empty if all checks pass).
        """
        problems = []
        stations = self._data["stations"]
        seen_names = set()
        raw_lines = {}

        for entry in stations:
            name = entry.get("name")
            if not name:
                problems.append("A station entry has no name")
                continue
            if name in seen_names:
                problems.append(f"Duplicate station entry: '{name}'")
            seen_names.add(name)
            raw_lines.setdefault(name, set()).update(entry.get("lines", []))
            if not entry.get("lines"):
                problems.append(f"Station '{name}' has no line information")

        connection_keys = set()
        for idx, conn in enumerate(self._data["connections"], start=1):
            src = conn.get("source")
            dst = conn.get("dest")
            line = conn.get("line")
            label = f"Connection #{idx} ({src} - {dst}, {line})"

            for name in (src, dst):
                if name not in raw_lines:
                    problems.append(f"{label}: station '{name}' is not in the station list")
            if src == dst:
                problems.append(f"{label}: source and destination are the same station")

            distance = conn.get("distance")
            if not isinstance(distance, int) or isinstance(distance, bool):
                problems.append(f"{label}: distance must be an integer")
            elif not MIN_DISTANCE_M <= distance <= MAX_DISTANCE_M:
                problems.append(
                    f"{label}: distance {distance} m is outside the plausible range "
                    f"[{MIN_DISTANCE_M}, {MAX_DISTANCE_M}]")

            for name in (src, dst):
                if name in raw_lines and line not in raw_lines[name]:
                    problems.append(f"{label}: line '{line}' is not listed for station '{name}'")

            key = (frozenset((src, dst)), line)
            if key in connection_keys:
                problems.append(f"{label}: duplicate connection")
            connection_keys.add(key)

        lines = self.all_lines()
        for required in required_lines:
            if required not in lines:
                problems.append(f"Main line '{required}' is missing from the data")
            elif len(self.line_stations(required)) < 2:
                problems.append(f"Main line '{required}' has too few stations")

        if self.graph.num_nodes:
            reachable = self._reachable_from(0)
            unreachable = [self.number_to_station[n] for n in self.graph.nodes() if n not in reachable]
            if unreachable:
                problems.append(
                    f"{len(unreachable)} station(s) not connected to the main network: "
                    + ", ".join(sorted(unreachable)[:10])
                    + (" ..." if len(unreachable) > 10 else ""))

        return problems
