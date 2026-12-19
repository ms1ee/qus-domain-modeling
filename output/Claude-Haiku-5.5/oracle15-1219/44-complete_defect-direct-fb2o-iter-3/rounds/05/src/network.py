"""Subway network model and data management.

SubwayNetwork holds the station/connection data, assigns station numbers,
builds the weighted Graph, and provides data maintenance operations
(adding lines, modifying stations, updating distances) and integrity checks.
"""

from collections import deque

from data_loader import load_subway_data
from models import Edge, Graph

# Main lines that must be present in the network.
REQUIRED_LINES = [
    "Line 1", "Line 2", "Line 4", "Line 5", "Line 6", "Line 8", "Line 10",
    "Line 13", "Line 14", "Line 15", "Changping Line", "Yizhuang Line",
    "Fangshan Line", "Airport Line",
]
# Plausible range for a single inter-station distance (meters).
MIN_SEGMENT_DISTANCE = 50
MAX_SEGMENT_DISTANCE = 5000


class SubwayNetwork:
    """In-memory model of the subway network.

    Attributes:
        graph: Graph built from the connections (vertices are station numbers).
        lines: mapping line name -> ordered list of station names on that line.
    """

    def __init__(self, data=None):
        if data is None:
            data = load_subway_data()
        self._stations, self._connections = self._normalize(data)
        self._rebuild()

    # ------------------------------------------------------------------
    # Construction helpers
    # ------------------------------------------------------------------
    @staticmethod
    def _normalize(data):
        """Validate raw JSON data and return (stations dict, connections list).

        stations: dict name -> list of lines (insertion ordered).
        Stations referenced only by connections are added automatically, and
        every connection line is recorded on both of its stations.
        """
        if not isinstance(data, dict):
            raise ValueError("Subway data must be a JSON object")
        raw_stations = data.get("stations")
        raw_connections = data.get("connections")
        if not isinstance(raw_stations, list) or not isinstance(raw_connections, list):
            raise ValueError("Subway data must contain 'stations' and 'connections' lists")

        stations = {}
        for item in raw_stations:
            try:
                name = str(item["name"]).strip()
                lines = [str(line) for line in item.get("lines", [])]
            except (KeyError, TypeError, AttributeError) as exc:
                raise ValueError(f"Malformed station entry: {item!r}") from exc
            existing = stations.setdefault(name, [])
            for line in lines:
                if line not in existing:
                    existing.append(line)

        connections = []
        for item in raw_connections:
            try:
                src = str(item["source"]).strip()
                dst = str(item["dest"]).strip()
                distance = int(item["distance"])
                line = str(item["line"]).strip()
            except (KeyError, TypeError, ValueError) as exc:
                raise ValueError(f"Malformed connection entry: {item!r}") from exc
            for name in (src, dst):
                station_lines = stations.setdefault(name, [])
                if line not in station_lines:
                    station_lines.append(line)
            connections.append({"source": src, "dest": dst, "distance": distance, "line": line})
        return stations, connections

    def _rebuild(self):
        """Recompute station numbers, the graph and the per-line station lists."""
        self._station_to_number = {}
        self._number_to_station = []
        self.graph = Graph()
        for name, lines in self._stations.items():
            number = len(self._number_to_station)
            self._station_to_number[name] = number
            self._number_to_station.append(name)
            self.graph.set_station_lines(name, lines)
            self.graph.add_vertex(number)

        self.lines = {}
        seen = set()
        for conn in self._connections:
            a = self._station_to_number[conn["source"]]
            b = self._station_to_number[conn["dest"]]
            line = conn["line"]
            key = (min(a, b), max(a, b), line)
            if key in seen:
                continue  # duplicate (e.g. both directions listed) - keep first
            seen.add(key)
            self.graph.add_edge(Edge(a, b, conn["distance"], line))
            line_stations = self.lines.setdefault(line, [])
            for name in (conn["source"], conn["dest"]):
                if name not in line_stations:
                    line_stations.append(name)

    # ------------------------------------------------------------------
    # Queries
    # ------------------------------------------------------------------
    def station_names(self):
        return list(self._stations)

    def has_station(self, name):
        return name in self._stations

    def standardize_station_name(self, name):
        """Return the official station name matching ``name``, or None.

        Whitespace is normalized and the match is case-insensitive.
        """
        if not isinstance(name, str):
            return None
        cleaned = " ".join(name.split())
        if not cleaned:
            return None
        if cleaned in self._stations:
            return cleaned
        folded = cleaned.casefold()
        for official in self._stations:
            if official.casefold() == folded:
                return official
        return None

    def number_of_station(self, name):
        """Return the station number for an official station name."""
        if name not in self._station_to_number:
            raise KeyError(f"Unknown station '{name}'")
        return self._station_to_number[name]

    def station_name(self, number):
        return self._number_to_station[number]

    def get_station_lines(self, name):
        if name not in self._stations:
            raise KeyError(f"Unknown station '{name}'")
        return list(self._stations[name])

    def get_transfer_stations(self):
        """Return a dict of station name -> lines for stations on several lines."""
        return {name: list(lines) for name, lines in self._stations.items() if len(lines) > 1}

    def get_line_names(self):
        return sorted(self.lines)

    def get_line_stations(self, line):
        return list(self.lines.get(line, []))

    # ------------------------------------------------------------------
    # Data updates
    # ------------------------------------------------------------------
    @staticmethod
    def _validate_distance(distance):
        if isinstance(distance, bool):
            raise ValueError("Distance must be a positive integer (meters)")
        try:
            value = int(distance)
        except (TypeError, ValueError) as exc:
            raise ValueError("Distance must be a positive integer (meters)") from exc
        if value <= 0:
            raise ValueError("Distance must be a positive integer (meters)")
        return value

    def add_line(self, line, segments):
        """Add a new line.

        Args:
            line: name of the new line (must not already exist).
            segments: list of (source name, dest name, distance in meters).
                Unknown stations are created automatically.
        """
        line = str(line).strip()
        if not line:
            raise ValueError("Line name must not be empty")
        if line in self.lines:
            raise ValueError(f"Line '{line}' already exists")
        if not segments:
            raise ValueError("A new line needs at least one segment")

        prepared = []
        for src, dst, distance in segments:
            src = str(src).strip()
            dst = str(dst).strip()
            if not src or not dst or src == dst:
                raise ValueError(f"Invalid segment between '{src}' and '{dst}'")
            prepared.append((src, dst, self._validate_distance(distance)))

        for src, dst, distance in prepared:
            for name in (src, dst):
                station_lines = self._stations.setdefault(name, [])
                if line not in station_lines:
                    station_lines.append(line)
            self._connections.append({"source": src, "dest": dst, "distance": distance, "line": line})
        self._rebuild()

    def modify_station(self, old_name, new_name=None, add_lines=(), remove_lines=()):
        """Rename a station and/or change the lines serving it."""
        if old_name not in self._stations:
            raise KeyError(f"Unknown station '{old_name}'")
        new_name = old_name if not new_name else " ".join(str(new_name).split())
        if new_name != old_name and new_name in self._stations:
            raise ValueError(f"Station '{new_name}' already exists")

        new_stations = {}
        for name, lines in self._stations.items():
            if name == old_name:
                updated = [line for line in lines if line not in remove_lines]
                for line in add_lines:
                    if line not in updated:
                        updated.append(line)
                new_stations[new_name] = updated
            else:
                new_stations[name] = lines
        self._stations = new_stations

        if new_name != old_name:
            for conn in self._connections:
                if conn["source"] == old_name:
                    conn["source"] = new_name
                if conn["dest"] == old_name:
                    conn["dest"] = new_name
        self._rebuild()

    def update_distance(self, source, dest, line, distance):
        """Update the distance of the connection between two stations on a line."""
        value = self._validate_distance(distance)
        matched = False
        for conn in self._connections:
            same_pair = {conn["source"], conn["dest"]} == {source, dest}
            if same_pair and conn["line"] == line:
                conn["distance"] = value
                matched = True
        if not matched:
            raise ValueError(f"No connection between '{source}' and '{dest}' on '{line}'")
        self._rebuild()

    def to_dict(self):
        """Return the network as a dict in the data-file format."""
        return {
            "stations": [{"name": name, "lines": list(lines)} for name, lines in self._stations.items()],
            "connections": [dict(conn) for conn in self._connections],
        }

    # ------------------------------------------------------------------
    # Integrity check
    # ------------------------------------------------------------------
    def check_integrity(self):
        """Run data integrity checks.

        Returns:
            list of message strings prefixed with 'ERROR:' or 'WARNING:'.
            An empty list means the data passed all checks.
        """
        problems = []

        # 1. Coverage of main lines
        for line in REQUIRED_LINES:
            stations = self.lines.get(line, [])
            if not stations:
                problems.append(f"ERROR: required line '{line}' is missing from the network")
            elif len(stations) < 2:
                problems.append(f"WARNING: line '{line}' has fewer than 2 stations")

        for name, lines in self._stations.items():
            if not lines:
                problems.append(f"WARNING: station '{name}' is not served by any line")

        # 2. Connection relationships and 3. distance accuracy
        distance_by_pair = {}
        for conn in self._connections:
            src, dst, line = conn["source"], conn["dest"], conn["line"]
            distance = conn["distance"]
            if src == dst:
                problems.append(f"ERROR: connection on '{line}' links station '{src}' to itself")
                continue
            for name in (src, dst):
                if line not in self._stations.get(name, []):
                    problems.append(f"WARNING: station '{name}' is not listed as serving '{line}'")
            if not isinstance(distance, int) or isinstance(distance, bool) or distance <= 0:
                problems.append(f"ERROR: invalid distance {distance!r} between '{src}' and '{dst}'")
                continue
            if distance < MIN_SEGMENT_DISTANCE or distance > MAX_SEGMENT_DISTANCE:
                problems.append(
                    f"WARNING: distance {distance} m between '{src}' and '{dst}' on '{line}' "
                    f"is outside the expected range {MIN_SEGMENT_DISTANCE}-{MAX_SEGMENT_DISTANCE} m"
                )
            key = (frozenset((src, dst)), line)
            if key in distance_by_pair and distance_by_pair[key] != distance:
                problems.append(
                    f"ERROR: conflicting distances between '{src}' and '{dst}' on '{line}': "
                    f"{distance_by_pair[key]} m vs {distance} m"
                )
            distance_by_pair.setdefault(key, distance)

        # Connectivity of the whole network
        if self._number_to_station:
            visited = {0}
            queue = deque([0])
            while queue:
                vertex = queue.popleft()
                for edge in self.graph.adj(vertex):
                    if edge.dest not in visited:
                        visited.add(edge.dest)
                        queue.append(edge.dest)
            unreachable = [self._number_to_station[n] for n in range(len(self._number_to_station))
                           if n not in visited]
            if unreachable:
                problems.append(
                    "ERROR: stations not connected to the rest of the network: "
                    + ", ".join(unreachable[:20])
                    + (" ..." if len(unreachable) > 20 else "")
                )
        return problems
