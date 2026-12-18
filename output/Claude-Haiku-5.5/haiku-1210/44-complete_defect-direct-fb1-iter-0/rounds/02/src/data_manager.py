"""
Data management for the subway dataset.

Provides update operations (adding lines, modifying stations, updating
distances) and integrity checks (station coverage, connection integrity,
distance accuracy and connectivity).
"""

from collections import deque

from data_loader import save_subway_data, DATA_FILE_PATH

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

MIN_REASONABLE_DISTANCE = 100       # meters
MAX_REASONABLE_DISTANCE = 10000     # meters

LEVEL_ERROR = "ERROR"
LEVEL_WARNING = "WARNING"


def _is_valid_distance(distance):
    return isinstance(distance, int) and not isinstance(distance, bool) and distance > 0


class DataManager:
    """Manage and verify the subway dataset dictionary in place.

    Attributes:
        data: dict with ``stations`` and ``connections`` lists.
    """

    def __init__(self, data):
        if not isinstance(data, dict):
            raise TypeError("data must be a dict")
        data.setdefault("stations", [])
        data.setdefault("connections", [])
        self.data = data

    # ------------------------------------------------------------------ helpers
    def _find_station(self, name):
        for station in self.data["stations"]:
            if station.get("name") == name:
                return station
        return None

    def station_names(self):
        return [station["name"] for station in self.data["stations"]]

    # ------------------------------------------------------------------ updates
    def add_line(self, line_name, station_names, distances):
        """Add a new line with its ordered stations and segment distances.

        Args:
            line_name: name of the new line (must not already exist).
            station_names: ordered list of station names on the line.
            distances: list of positive integer distances (meters), one per
                consecutive pair of stations.

        Raises:
            ValueError: on invalid input or duplicate line name.
        """
        line_name = (line_name or "").strip()
        if not line_name:
            raise ValueError("line name must not be empty")
        if len(station_names) < 2:
            raise ValueError("a line needs at least two stations")
        if len(set(station_names)) != len(station_names):
            raise ValueError("station sequence must not contain duplicates")
        if len(distances) != len(station_names) - 1:
            raise ValueError("number of distances must be one less than number of stations")
        for distance in distances:
            if not _is_valid_distance(distance):
                raise ValueError(f"invalid distance {distance!r}; must be a positive integer")

        for station in self.data["stations"]:
            if line_name in station.get("lines", []):
                raise ValueError(f"line '{line_name}' already exists")
        for conn in self.data["connections"]:
            if conn.get("line") == line_name:
                raise ValueError(f"line '{line_name}' already exists")

        for name in station_names:
            entry = self._find_station(name)
            if entry is None:
                self.data["stations"].append({"name": name, "lines": [line_name]})
            elif line_name not in entry.setdefault("lines", []):
                entry["lines"].append(line_name)

        for source, dest, distance in zip(station_names, station_names[1:], distances):
            self.data["connections"].append({
                "source": source,
                "dest": dest,
                "distance": distance,
                "line": line_name,
            })

    def modify_station(self, old_name, new_name=None, lines=None):
        """Rename a station and/or replace its line list.

        Raises:
            KeyError: if ``old_name`` does not exist.
            ValueError: if ``new_name`` already exists.
        """
        entry = self._find_station(old_name)
        if entry is None:
            raise KeyError(f"station '{old_name}' does not exist")
        if new_name is not None and new_name.strip() and new_name.strip() != old_name:
            new_name = new_name.strip()
            if self._find_station(new_name) is not None:
                raise ValueError(f"station '{new_name}' already exists")
            entry["name"] = new_name
            for conn in self.data["connections"]:
                if conn.get("source") == old_name:
                    conn["source"] = new_name
                if conn.get("dest") == old_name:
                    conn["dest"] = new_name
        if lines is not None:
            entry["lines"] = list(lines)
        return entry

    def update_distance(self, source, dest, distance, line=None):
        """Update the distance between two adjacent stations.

        If no connection exists between them and ``line`` is given, a new
        connection is created.

        Raises:
            ValueError: if the distance is invalid.
            KeyError: if no connection exists and no line/stations are valid.
        """
        if not _is_valid_distance(distance):
            raise ValueError(f"invalid distance {distance!r}; must be a positive integer")
        for conn in self.data["connections"]:
            if {conn.get("source"), conn.get("dest")} == {source, dest}:
                conn["distance"] = distance
                return conn
        if line is None:
            raise KeyError(f"no connection between '{source}' and '{dest}'; provide a line to create it")
        if self._find_station(source) is None or self._find_station(dest) is None:
            raise KeyError("both stations must exist to create a connection")
        conn = {"source": source, "dest": dest, "distance": distance, "line": line}
        self.data["connections"].append(conn)
        return conn

    def save(self, path=DATA_FILE_PATH):
        """Persist the current dataset to ``path``."""
        save_subway_data(self.data, path)

    # ------------------------------------------------------------ integrity
    def check_integrity(self):
        """Run all integrity checks.

        Returns:
            list[tuple[str, str]]: list of ``(level, message)`` pairs where
            level is ``ERROR`` or ``WARNING``. An empty list means no issues.
        """
        issues = []
        stations = self.data["stations"]
        connections = self.data["connections"]

        # Station data
        names = []
        seen = set()
        all_lines = set()
        station_lines = {}
        for station in stations:
            name = station.get("name")
            if name in seen:
                issues.append((LEVEL_ERROR, f"duplicate station name '{name}'"))
            seen.add(name)
            names.append(name)
            lines = station.get("lines", [])
            station_lines[name] = set(lines)
            all_lines.update(lines)
            if not lines:
                issues.append((LEVEL_WARNING, f"station '{name}' is not assigned to any line"))
        name_set = set(names)

        # Coverage of main lines
        for line in REQUIRED_MAIN_LINES:
            count = sum(1 for lines in station_lines.values() if line in lines)
            if count == 0:
                issues.append((LEVEL_ERROR, f"main line '{line}' is not covered by station data"))
            elif count < 2:
                issues.append((LEVEL_WARNING, f"main line '{line}' has only {count} station"))

        connection_lines = {conn.get("line") for conn in connections}
        for line in REQUIRED_MAIN_LINES:
            if line in all_lines and line not in connection_lines:
                issues.append((LEVEL_WARNING, f"main line '{line}' has no connection data"))

        # Connection integrity and distance accuracy
        adjacency = {name: set() for name in name_set}
        seen_pairs = set()
        for index, conn in enumerate(connections):
            src = conn.get("source")
            dst = conn.get("dest")
            line = conn.get("line")
            distance = conn.get("distance")
            label = f"connection #{index} ({src} - {dst}, {line})"

            if src not in name_set:
                issues.append((LEVEL_ERROR, f"{label}: source station does not exist"))
            if dst not in name_set:
                issues.append((LEVEL_ERROR, f"{label}: destination station does not exist"))
            if src == dst:
                issues.append((LEVEL_ERROR, f"{label}: self-loop connection"))

            if not _is_valid_distance(distance):
                issues.append((LEVEL_ERROR, f"{label}: invalid distance {distance!r}"))
            elif distance < MIN_REASONABLE_DISTANCE or distance > MAX_REASONABLE_DISTANCE:
                issues.append((LEVEL_WARNING, f"{label}: distance {distance} m is outside the expected range"))

            if line not in all_lines:
                issues.append((LEVEL_WARNING, f"{label}: line is not listed for any station"))
            else:
                for endpoint in (src, dst):
                    if endpoint in station_lines and line not in station_lines[endpoint]:
                        issues.append((LEVEL_WARNING, f"{label}: station '{endpoint}' is not on this line"))

            pair_key = (frozenset((src, dst)), line)
            if pair_key in seen_pairs:
                issues.append((LEVEL_WARNING, f"{label}: duplicate connection"))
            seen_pairs.add(pair_key)

            if src in adjacency and dst in adjacency:
                adjacency[src].add(dst)
                adjacency[dst].add(src)

        # Isolated stations and connectivity
        for name in names:
            if not adjacency.get(name):
                issues.append((LEVEL_WARNING, f"station '{name}' has no connections"))

        visited = set()
        components = 0
        for name in names:
            if name in visited:
                continue
            components += 1
            queue = deque([name])
            visited.add(name)
            while queue:
                current = queue.popleft()
                for neighbour in adjacency.get(current, ()):
                    if neighbour not in visited:
                        visited.add(neighbour)
                        queue.append(neighbour)
        if components > 1:
            issues.append((LEVEL_WARNING, f"network is split into {components} disconnected components"))

        return issues

    @staticmethod
    def has_errors(issues):
        """Return True if any issue in the list is an ERROR."""
        return any(level == LEVEL_ERROR for level, _ in issues)
