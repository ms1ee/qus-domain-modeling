"""Subway network management.

This module owns the station registry (station_to_number mapping), the
weighted graph built from it, data update operations (adding lines,
modifying stations, updating distances) and the data integrity checks.
"""

from collections import deque

from data_loader import load_subway_data
from errors import DataError, StationNotFoundError
from models import Edge, Graph

# Plausible bounds for a single inter-station segment, in meters.
MIN_INTER_STATION_DISTANCE = 100
MAX_INTER_STATION_DISTANCE = 10000

# Representative stations of main lines used for the coverage check.
REPRESENTATIVE_STATIONS = {
    "Line 1": ["Pingguoyuan", "Xidan", "Tiananmen East"],
    "Line 2": ["Xizhimen", "Dongzhimen", "Qianmen"],
    "Line 5": ["Songjiazhuang", "Dongdaqiao"],
    "Line 10": ["Tuanjiehu"],
}


class SubwayNetwork:
    """Station registry and weighted graph of the Beijing Subway.

    Attributes:
        station_to_number: dict mapping official station name -> station number.
        number_to_station: list mapping station number -> official station name.
        graph: Graph instance with undirected weighted edges (weight = meters).
    """

    def __init__(self, data=None):
        if data is None:
            data = load_subway_data()
        self._stations = []        # list of {"name": str, "lines": [str]}
        self._connections = []     # list of {"source", "dest", "distance", "line"}
        self.station_to_number = {}
        self.number_to_station = []
        self.graph = Graph()
        self._name_index = {}      # normalized key -> official name
        self._load(data)
        self._rebuild()

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------
    @staticmethod
    def _normalize_key(name):
        """Normalize a station name for matching (case, spaces, '站' suffix)."""
        key = "".join(name.split()).lower()
        if key.endswith("站"):
            key = key[:-1]
        return key

    @staticmethod
    def _validate_distance(distance):
        """Ensure a distance is a positive integer number of meters."""
        if isinstance(distance, bool) or not isinstance(distance, int) or distance <= 0:
            raise DataError(
                f"distance must be a positive integer number of meters, got {distance!r}"
            )
        return distance

    def _find_station_record(self, official_name):
        """Return the internal station record with the exact official name."""
        for record in self._stations:
            if record["name"] == official_name:
                return record
        return None

    def _make_connection(self, source, dest, distance, line):
        """Validate connection fields and build a connection record."""
        if not isinstance(source, str) or not isinstance(dest, str):
            raise DataError("connection endpoints must be strings")
        if not isinstance(line, str) or not line.strip():
            raise DataError("connection line must be a non-empty string")
        if self._find_station_record(source) is None:
            raise DataError(f"connection references unknown station '{source}'")
        if self._find_station_record(dest) is None:
            raise DataError(f"connection references unknown station '{dest}'")
        return {
            "source": source,
            "dest": dest,
            "distance": self._validate_distance(distance),
            "line": line.strip(),
        }

    def _load(self, data):
        """Parse and validate the raw dataset dictionary."""
        if not isinstance(data, dict):
            raise DataError("subway data must be a JSON object")
        stations = data.get("stations")
        connections = data.get("connections")
        if not isinstance(stations, list) or not isinstance(connections, list):
            raise DataError("subway data must contain 'stations' and 'connections' lists")

        for item in stations:
            if not isinstance(item, dict):
                raise DataError("each station entry must be an object")
            name = item.get("name")
            if not isinstance(name, str) or not name.strip():
                raise DataError(f"invalid station name: {name!r}")
            name = name.strip()
            lines = item.get("lines", [])
            if not isinstance(lines, list) or not all(isinstance(x, str) for x in lines):
                raise DataError(f"station '{name}' has invalid line list")
            if self._find_station_record(name) is not None:
                raise DataError(f"duplicate station name: '{name}'")
            self._stations.append({"name": name, "lines": list(lines)})

        for item in connections:
            if not isinstance(item, dict):
                raise DataError("each connection entry must be an object")
            for key in ("source", "dest", "distance", "line"):
                if key not in item:
                    raise DataError(f"connection is missing field '{key}'")
            self._connections.append(
                self._make_connection(
                    item["source"], item["dest"], item["distance"], item["line"]
                )
            )

    def _rebuild(self):
        """Rebuild station numbering, name index and graph from the records."""
        self.station_to_number = {}
        self.number_to_station = []
        self._name_index = {}
        self.graph = Graph()
        for number, record in enumerate(self._stations):
            name = record["name"]
            self.station_to_number[name] = number
            self.number_to_station.append(name)
            self._name_index[self._normalize_key(name)] = name
            self.graph.add_vertex(number)
            self.graph.set_station_lines(name, record["lines"])
        for conn in self._connections:
            self.graph.add_edge(
                Edge(
                    self.station_to_number[conn["source"]],
                    self.station_to_number[conn["dest"]],
                    conn["distance"],
                    conn["line"],
                )
            )

    # ------------------------------------------------------------------
    # Query API
    # ------------------------------------------------------------------
    def standardize_name(self, name):
        """Return the official station name matching the input, or None."""
        if not isinstance(name, str):
            return None
        return self._name_index.get(self._normalize_key(name))

    def has_station(self, name):
        """Return True if the name matches an official station."""
        return self.standardize_name(name) is not None

    def _require_station(self, name):
        """Return the official name or raise StationNotFoundError."""
        official = self.standardize_name(name)
        if official is None:
            raise StationNotFoundError(name, "Station")
        return official

    def official_names(self):
        """Return all official station names in numbering order."""
        return list(self.number_to_station)

    def number_of(self, name):
        """Return the station number for a station name."""
        return self.station_to_number[self._require_station(name)]

    def name_of(self, number):
        """Return the official station name for a station number."""
        return self.number_to_station[number]

    def station_lines(self, name):
        """Return the list of lines serving the station."""
        return self.graph.get_station_lines(self._require_station(name))

    def line_names(self):
        """Return a sorted list of all line names in the network."""
        lines = set()
        for record in self._stations:
            lines.update(record["lines"])
        for conn in self._connections:
            lines.add(conn["line"])
        return sorted(lines)

    def line_stations(self, line):
        """Return the stations serving a line, in dataset order."""
        return [rec["name"] for rec in self._stations if line in rec["lines"]]

    def connections(self):
        """Return a copy of the connection records."""
        return [dict(c) for c in self._connections]

    # ------------------------------------------------------------------
    # Data update API
    # ------------------------------------------------------------------
    def add_line(self, line_name, station_names, distances):
        """Add a new line with an ordered station sequence and segment distances.

        Stations that already exist are reused (and gain the new line as a
        transfer), unknown stations are created.

        Args:
            line_name: name of the new line, e.g. "Line 99".
            station_names: ordered list of station names on the line.
            distances: list of integer meter distances, one per adjacent pair.
        """
        if not isinstance(line_name, str) or not line_name.strip():
            raise DataError("line name must be a non-empty string")
        line_name = line_name.strip()
        if line_name in self.line_names():
            raise DataError(f"line '{line_name}' already exists")
        if len(station_names) < 2:
            raise DataError("a line needs at least two stations")
        if len(distances) != len(station_names) - 1:
            raise DataError("distances must have one entry per adjacent station pair")

        official = []
        for raw in station_names:
            if not isinstance(raw, str) or not raw.strip():
                raise DataError("station names must be non-empty strings")
            std = self.standardize_name(raw)
            official.append(std if std is not None else raw.strip())
        if len(set(official)) != len(official):
            raise DataError("line station sequence contains duplicate stations")
        for distance in distances:
            self._validate_distance(distance)

        for name in official:
            record = self._find_station_record(name)
            if record is None:
                self._stations.append({"name": name, "lines": [line_name]})
            elif line_name not in record["lines"]:
                record["lines"].append(line_name)
        for i, distance in enumerate(distances):
            self._connections.append(
                {
                    "source": official[i],
                    "dest": official[i + 1],
                    "distance": distance,
                    "line": line_name,
                }
            )
        self._rebuild()

    def modify_station(self, station_name, new_name=None, lines=None):
        """Rename a station and/or replace its line list.

        Returns:
            The (possibly new) official name of the station.
        """
        official = self._require_station(station_name)
        record = self._find_station_record(official)

        if new_name is not None:
            if not isinstance(new_name, str) or not new_name.strip():
                raise DataError("new station name must be a non-empty string")
            new_name = new_name.strip()
            existing = self.standardize_name(new_name)
            if existing is not None and existing != official:
                raise DataError(f"station '{new_name}' already exists")
            for conn in self._connections:
                if conn["source"] == official:
                    conn["source"] = new_name
                if conn["dest"] == official:
                    conn["dest"] = new_name
            record["name"] = new_name

        if lines is not None:
            if not isinstance(lines, list) or not all(
                isinstance(x, str) and x.strip() for x in lines
            ):
                raise DataError("lines must be a list of non-empty strings")
            record["lines"] = [x.strip() for x in lines]

        self._rebuild()
        return record["name"]

    def update_distance(self, station_a, station_b, distance, line=None):
        """Update the distance of the connection(s) between two adjacent stations.

        Returns:
            The number of connections that were updated.
        """
        a = self._require_station(station_a)
        b = self._require_station(station_b)
        self._validate_distance(distance)
        matches = [
            conn for conn in self._connections
            if {conn["source"], conn["dest"]} == {a, b}
            and (line is None or conn["line"] == line)
        ]
        if not matches:
            raise DataError(f"no connection found between '{a}' and '{b}'")
        for conn in matches:
            conn["distance"] = distance
        self._rebuild()
        return len(matches)

    # ------------------------------------------------------------------
    # Integrity checks
    # ------------------------------------------------------------------
    def _bfs(self, adjacency, start):
        """Return the set of nodes reachable from start in an adjacency dict."""
        seen = {start}
        queue = deque([start])
        while queue:
            node = queue.popleft()
            for nxt in adjacency.get(node, ()):
                if nxt not in seen:
                    seen.add(nxt)
                    queue.append(nxt)
        return seen

    def check_integrity(self):
        """Run data integrity checks.

        Checks performed:
            * coverage of representative stations of main lines;
            * connection integrity (endpoints, line membership, duplicates,
              self-loops, per-line and global connectivity);
            * distance accuracy (plausible positive ranges).

        Returns:
            A list of human-readable problem descriptions. An empty list
            means all checks passed.
        """
        issues = []
        present_lines = set(self.line_names())

        # 1. Coverage of representative stations.
        for line, reps in REPRESENTATIVE_STATIONS.items():
            if line not in present_lines:
                issues.append(f"Coverage: main line '{line}' is not present in the network")
                continue
            for rep in reps:
                if rep not in self.station_to_number:
                    issues.append(
                        f"Coverage: representative station '{rep}' of {line} is missing"
                    )

        for record in self._stations:
            if not record["lines"]:
                issues.append(f"Coverage: station '{record['name']}' does not belong to any line")

        # 2. Connection integrity and 3. distance accuracy.
        seen_keys = set()
        for conn in self._connections:
            s, d, line, dist = conn["source"], conn["dest"], conn["line"], conn["distance"]
            if s == d:
                issues.append(f"Connection: station '{s}' is connected to itself on {line}")
            key = (min(s, d), max(s, d), line)
            if key in seen_keys:
                issues.append(f"Connection: duplicate segment {s} - {d} on {line}")
            seen_keys.add(key)
            for endpoint in (s, d):
                rec = self._find_station_record(endpoint)
                if rec is None or line not in rec["lines"]:
                    issues.append(
                        f"Connection: station '{endpoint}' does not list line '{line}'"
                    )
            if not (MIN_INTER_STATION_DISTANCE <= dist <= MAX_INTER_STATION_DISTANCE):
                issues.append(
                    f"Accuracy: distance {s} - {d} ({line}) = {dist} m is outside "
                    f"the plausible range {MIN_INTER_STATION_DISTANCE}-"
                    f"{MAX_INTER_STATION_DISTANCE} m"
                )

        # Per-line connectivity.
        for line in sorted(present_lines):
            adjacency = {}
            for conn in self._connections:
                if conn["line"] == line:
                    adjacency.setdefault(conn["source"], set()).add(conn["dest"])
                    adjacency.setdefault(conn["dest"], set()).add(conn["source"])
            if not adjacency:
                continue
            start = next(iter(adjacency))
            reachable = self._bfs(adjacency, start)
            for node in adjacency:
                if node not in reachable:
                    issues.append(f"Connectivity: station '{node}' is disconnected on {line}")
            for name in self.line_stations(line):
                if name not in adjacency:
                    issues.append(
                        f"Connectivity: station '{name}' lists {line} but has no segment on it"
                    )

        # Global connectivity.
        if self._stations:
            global_adj = {}
            for vertex in self.graph.vertices():
                global_adj[vertex] = [edge.other(vertex) for edge in self.graph.adjacent(vertex)]
            reached = self._bfs(global_adj, 0)
            for number, name in enumerate(self.number_to_station):
                if number not in reached:
                    issues.append(f"Connectivity: station '{name}' is not connected to the network")

        return issues
