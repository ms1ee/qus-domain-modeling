"""Subway network management: data import, graph building, updates and checks.

Maps station names to integer numbers, builds the weighted ``Graph`` used by
the path algorithms, and offers data maintenance operations (adding lines,
renaming/modifying stations, updating distances) plus integrity checks.
"""

import re
from collections import deque

from data_loader import DATA_FILE_PATH, load_subway_data
from models import Edge, Graph

# Lines the system is expected to cover.
MAIN_LINES = [
    "Line 1", "Line 2", "Line 4", "Line 5", "Line 6", "Line 8", "Line 10",
    "Line 13", "Line 14", "Line 15", "Changping Line", "Yizhuang Line",
    "Fangshan Line", "Airport Line",
]

# One representative station per main line, used for coverage checks.
REPRESENTATIVE_STATIONS = {
    "Line 1": "Pingguoyuan",
    "Line 2": "Dongzhimen",
    "Line 4": "Beijing Zoo",
    "Line 5": "Songjiazhuang",
    "Line 6": "Beihai North",
    "Line 8": "Zhushikou",
    "Line 10": "Yonghegong Lama Temple",
    "Line 13": "Xi'erqi",
    "Line 14": "Xiju",
    "Line 15": "Sihui East",
    "Changping Line": "Nanshao",
    "Yizhuang Line": "Yizhuang Bridge",
    "Fangshan Line": "Yancun",
    "Airport Line": "Terminal 3",
}

# Distances above this value between adjacent stations trigger a warning.
MAX_REASONABLE_DISTANCE_M = 10000


def normalize_name(name):
    """Normalize a station name for lenient matching (case/space/punctuation insensitive)."""
    return re.sub(r"[^0-9a-z]", "", str(name).lower())


class SubwayNetwork:
    """In-memory model of the subway network.

    Attributes:
        stations: dict of station name -> list of line names (insertion ordered).
        connections: list of dicts with keys source, dest, distance, line.
        station_to_number: dict station name -> station number.
        number_to_station: list mapping station number -> station name.
        graph: the ``Graph`` built from the current data.
    """

    def __init__(self, data=None, path=DATA_FILE_PATH):
        if data is None:
            data = load_subway_data(path)
        self.stations = {}
        self.connections = []
        self.station_to_number = {}
        self.number_to_station = []
        self.graph = Graph()
        self._normalized = {}
        self._load_warnings = []
        self._load(data)
        self._rebuild()

    # ------------------------------------------------------------ loading/build
    def _load(self, data):
        """Populate internal structures from the raw JSON dictionary."""
        if not isinstance(data, dict):
            raise ValueError("Subway data must be a dictionary")
        try:
            for entry in data.get("stations", []):
                name = str(entry["name"]).strip()
                if not name:
                    continue
                lines = [str(x) for x in entry.get("lines", [])]
                if name in self.stations:
                    for line in lines:
                        if line not in self.stations[name]:
                            self.stations[name].append(line)
                else:
                    self.stations[name] = lines

            for conn in data.get("connections", []):
                src = str(conn["source"]).strip()
                dst = str(conn["dest"]).strip()
                line = str(conn["line"]).strip()
                distance = int(round(float(conn["distance"])))
                for endpoint in (src, dst):
                    if endpoint not in self.stations:
                        self.stations[endpoint] = [line]
                        self._load_warnings.append(
                            f"Station '{endpoint}' appears in connections but not in station list"
                        )
                self.connections.append(
                    {"source": src, "dest": dst, "distance": distance, "line": line}
                )
        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError(f"Malformed subway data: {exc}") from exc

    def _rebuild(self):
        """Recompute station numbering, name index and the graph."""
        self.station_to_number = {name: i for i, name in enumerate(self.stations)}
        self.number_to_station = list(self.stations)
        self._normalized = {normalize_name(n): n for n in self.stations}
        self.graph = Graph()
        for name, lines in self.stations.items():
            number = self.station_to_number[name]
            self.graph.add_station(number)
            self.graph.set_station_lines(name, lines)
        for conn in self.connections:
            self.graph.add_edge(
                Edge(
                    self.station_to_number[conn["source"]],
                    self.station_to_number[conn["dest"]],
                    conn["distance"],
                    conn["line"],
                )
            )

    # ------------------------------------------------------------------ queries
    def standardize_station(self, name):
        """Map user input to an official station name, or None if unknown."""
        key = normalize_name(name)
        if not key:
            return None
        return self._normalized.get(key)

    def has_station(self, name):
        return name in self.stations

    def name_of(self, number):
        """Return the station name for a station number."""
        return self.number_to_station[number]

    def number_of(self, name):
        """Return the station number for an official station name."""
        return self.station_to_number[name]

    def get_lines(self, name):
        """Return a copy of the lines a station belongs to."""
        return list(self.stations[name])

    def transfer_stations(self):
        """Return dict of station name -> lines for stations on multiple lines."""
        return {n: list(l) for n, l in self.stations.items() if len(l) > 1}

    def all_lines(self):
        """Return a sorted list of all line names in the network."""
        lines = set()
        for station_lines in self.stations.values():
            lines.update(station_lines)
        lines.update(c["line"] for c in self.connections)
        return sorted(lines)

    # ------------------------------------------------------------- data update
    def add_line(self, line_name, station_names, distances):
        """Add a new line with an ordered station sequence and segment distances.

        Args:
            line_name: Name of the new line.
            station_names: Ordered list of at least two station names.
            distances: List of positive integer distances (meters), one fewer
                than the number of stations.

        Raises:
            ValueError: On invalid input or if the line already exists.
        """
        line_name = str(line_name).strip()
        if not line_name:
            raise ValueError("Line name must not be empty")
        if line_name in self.all_lines():
            raise ValueError(f"Line '{line_name}' already exists")
        station_names = [str(s).strip() for s in station_names]
        if len(station_names) < 2:
            raise ValueError("A line needs at least two stations")
        if len(distances) != len(station_names) - 1:
            raise ValueError("Number of distances must be one less than number of stations")
        for d in distances:
            self._validate_distance(d)

        for name in station_names:
            if name not in self.stations:
                self.stations[name] = [line_name]
            elif line_name not in self.stations[name]:
                self.stations[name].append(line_name)

        for i, d in enumerate(distances):
            self.connections.append(
                {"source": station_names[i], "dest": station_names[i + 1],
                 "distance": int(d), "line": line_name}
            )
        self._rebuild()

    def modify_station(self, name, new_name=None, lines=None):
        """Rename a station and/or replace its list of lines.

        Raises:
            KeyError: If the station does not exist.
            ValueError: If the new name is already used.
        """
        if name not in self.stations:
            raise KeyError(f"Station '{name}' does not exist")
        if lines is not None:
            self.stations[name] = [str(l) for l in lines]
        if new_name and new_name != name:
            new_name = str(new_name).strip()
            if new_name in self.stations:
                raise ValueError(f"Station '{new_name}' already exists")
            self.stations = {
                (new_name if n == name else n): l for n, l in self.stations.items()
            }
            for conn in self.connections:
                if conn["source"] == name:
                    conn["source"] = new_name
                if conn["dest"] == name:
                    conn["dest"] = new_name
        self._rebuild()

    def update_distance(self, source, dest, distance, line=None):
        """Update the distance of connections between two stations.

        Args:
            source: One station name.
            dest: The adjacent station name.
            distance: New positive integer distance in meters.
            line: Optional line name to restrict the update.

        Returns:
            int: Number of connections updated.

        Raises:
            KeyError: If no matching connection exists.
        """
        self._validate_distance(distance)
        matched = 0
        for conn in self.connections:
            same_pair = {conn["source"], conn["dest"]} == {source, dest}
            if same_pair and (line is None or conn["line"] == line):
                conn["distance"] = int(distance)
                matched += 1
        if not matched:
            raise KeyError(f"No connection between '{source}' and '{dest}'")
        self._rebuild()
        return matched

    @staticmethod
    def _validate_distance(distance):
        if isinstance(distance, bool) or not isinstance(distance, (int, float)):
            raise ValueError("Distance must be a number")
        if distance <= 0:
            raise ValueError("Distance must be positive")

    # ----------------------------------------------------------- integrity check
    def check_data(self):
        """Run data integrity checks.

        Returns:
            tuple: ``(errors, warnings)``, two lists of human-readable strings.
        """
        errors = []
        warnings = list(self._load_warnings)

        if not self.stations:
            errors.append("No stations loaded")

        # Coverage of main lines and representative stations.
        present_lines = set(self.all_lines())
        for line in MAIN_LINES:
            if line not in present_lines:
                warnings.append(f"Main line '{line}' has no data")
            rep = REPRESENTATIVE_STATIONS.get(line)
            if rep and rep not in self.stations:
                warnings.append(f"Representative station '{rep}' of {line} is missing")

        # Connection integrity and distance accuracy.
        seen = set()
        for conn in self.connections:
            src, dst, line, dist = conn["source"], conn["dest"], conn["line"], conn["distance"]
            if src == dst:
                errors.append(f"Self-loop connection at '{src}' on {line}")
            for endpoint in (src, dst):
                if endpoint not in self.stations:
                    errors.append(f"Connection endpoint '{endpoint}' is not a known station")
                elif line not in self.stations[endpoint]:
                    errors.append(f"Station '{endpoint}' is not listed on line '{line}'")
            if dist <= 0:
                errors.append(f"Non-positive distance {dist} between '{src}' and '{dst}'")
            elif dist > MAX_REASONABLE_DISTANCE_M:
                warnings.append(
                    f"Unusually long distance {dist} m between '{src}' and '{dst}'"
                )
            key = (min(src, dst), max(src, dst), line)
            if key in seen:
                warnings.append(f"Duplicate connection '{src}' - '{dst}' on {line}")
            seen.add(key)

        for name, lines in self.stations.items():
            if not lines:
                warnings.append(f"Station '{name}' belongs to no line")

        # Connectivity check (BFS over undirected adjacency).
        if self.stations:
            start = next(iter(self.stations))
            visited = {start}
            queue = deque([start])
            adjacency = {}
            for conn in self.connections:
                adjacency.setdefault(conn["source"], []).append(conn["dest"])
                adjacency.setdefault(conn["dest"], []).append(conn["source"])
            while queue:
                cur = queue.popleft()
                for nxt in adjacency.get(cur, []):
                    if nxt not in visited:
                        visited.add(nxt)
                        queue.append(nxt)
            unreachable = [n for n in self.stations if n not in visited]
            for name in unreachable[:20]:
                errors.append(f"Station '{name}' is not connected to the network")
            if len(unreachable) > 20:
                errors.append(f"... and {len(unreachable) - 20} more disconnected stations")

        return errors, warnings
