"""Data management: integrity checks and update operations on the subway dataset."""

from collections import deque

from data_loader import DATA_FILE_PATH, load_subway_data, save_subway_data
from errors import DataError, UnknownStationError
from network import SubwayNetwork

# Main lines that must be represented in the dataset (coverage check).
MAIN_LINES = (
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

# Minimum number of stations expected on each main line.
REPRESENTATIVE_MIN_STATIONS = 2
# Plausible range for distances between adjacent stations (meters).
MIN_REASONABLE_DISTANCE_M = 100
MAX_REASONABLE_DISTANCE_M = 5000


def _validate_distance(distance):
    if isinstance(distance, bool):
        raise ValueError("distance must be a number of meters")
    try:
        value = float(distance)
    except (TypeError, ValueError) as exc:
        raise ValueError("distance must be a number of meters") from exc
    if value <= 0:
        raise ValueError("distance must be positive")
    return int(round(value))


class DataManager:
    """Owns the raw dataset and provides integrity checks and update operations."""

    def __init__(self, path=DATA_FILE_PATH, data=None):
        self.path = path
        self.data = data if data is not None else load_subway_data(path)
        self._network = None

    @property
    def network(self):
        """Network model built from the current data (rebuilt after every update)."""
        if self._network is None:
            self._network = SubwayNetwork(self.data)
        return self._network

    def _invalidate(self):
        self._network = None

    # ------------------------------------------------------------- updates
    def add_line(self, line_name, station_names, distances):
        """Add a new line with its ordered stations and the distances between neighbours (meters)."""
        line_name = str(line_name).strip()
        if not line_name:
            raise ValueError("line name must not be empty")
        stations = self.data["stations"]
        connections = self.data["connections"]
        if any(line_name in entry.get("lines", []) for entry in stations) or any(
            conn.get("line") == line_name for conn in connections
        ):
            raise ValueError(f"Line '{line_name}' already exists")
        names = [str(name).strip() for name in station_names]
        if len(names) < 2:
            raise ValueError("a line needs at least two stations")
        if len(set(names)) != len(names):
            raise ValueError("a line cannot list the same station twice")
        if len(distances) != len(names) - 1:
            raise ValueError("number of distances must be one less than number of stations")
        validated = [_validate_distance(distance) for distance in distances]

        index = {entry["name"]: entry for entry in stations}
        for name in names:
            entry = index.get(name)
            if entry is None:
                entry = {"name": name, "lines": []}
                stations.append(entry)
                index[name] = entry
            if line_name not in entry["lines"]:
                entry["lines"].append(line_name)
        for position, distance in enumerate(validated):
            connections.append(
                {
                    "source": names[position],
                    "dest": names[position + 1],
                    "distance": distance,
                    "line": line_name,
                }
            )
        self._invalidate()

    def modify_station(self, name, new_name=None, lines=None):
        """Rename a station and/or replace its line list."""
        entry = next((item for item in self.data["stations"] if item["name"] == name), None)
        if entry is None:
            raise DataError(f"Station '{name}' does not exist in the dataset")
        if new_name and new_name != name:
            new_name = str(new_name).strip()
            if any(item["name"] == new_name for item in self.data["stations"]):
                raise DataError(f"Station '{new_name}' already exists")
            for conn in self.data["connections"]:
                if conn.get("source") == name:
                    conn["source"] = new_name
                if conn.get("dest") == name:
                    conn["dest"] = new_name
            entry["name"] = new_name
        if lines is not None:
            entry["lines"] = [str(line).strip() for line in lines if str(line).strip()]
        self._invalidate()
        return entry

    def update_distance(self, source, dest, distance, line=None):
        """Update the distance between two adjacent stations. Returns the number of connections changed."""
        value = _validate_distance(distance)
        matched = 0
        for conn in self.data["connections"]:
            pair_matches = {conn.get("source"), conn.get("dest")} == {source, dest}
            if pair_matches and (line is None or conn.get("line") == line):
                conn["distance"] = value
                matched += 1
        if matched == 0:
            raise DataError(f"No connection found between '{source}' and '{dest}'")
        self._invalidate()
        return matched

    def save(self, path=None):
        """Persist the dataset to disk."""
        return save_subway_data(self.data, path or self.path)

    # ------------------------------------------------------------ integrity
    def check_integrity(self):
        """Run coverage, connection, and distance checks.

        Returns a list of messages prefixed with 'ERROR:' or 'WARNING:'.
        An empty list means the dataset passed all checks.
        """
        issues = []
        stations = self.data.get("stations", [])
        connections = self.data.get("connections", [])

        # Station names must be unique.
        names = [entry.get("name") for entry in stations]
        seen = set()
        for name in names:
            if name in seen:
                issues.append(f"ERROR: duplicate station name '{name}'")
            seen.add(name)
        station_lines = {entry.get("name"): set(entry.get("lines", [])) for entry in stations}

        # 1. Coverage of representative main lines.
        for line in MAIN_LINES:
            count = sum(1 for lines in station_lines.values() if line in lines)
            if count == 0:
                issues.append(f"ERROR: main line '{line}' has no stations in the dataset")
            elif count < REPRESENTATIVE_MIN_STATIONS:
                issues.append(
                    f"WARNING: main line '{line}' has only {count} station(s) in the dataset"
                )

        # 2. Connection integrity and 3. distance accuracy.
        adjacency = {}
        connected_stations = set()
        duplicate_keys = set()
        for conn in connections:
            source = conn.get("source")
            dest = conn.get("dest")
            line = conn.get("line")
            distance = conn.get("distance")
            label = f"connection {source}-{dest} ({line})"
            ok = True
            if source not in station_lines:
                issues.append(f"ERROR: {label} references unknown station '{source}'")
                ok = False
            if dest not in station_lines:
                issues.append(f"ERROR: {label} references unknown station '{dest}'")
                ok = False
            if source == dest:
                issues.append(f"ERROR: {label} connects a station to itself")
                ok = False
            if ok and line not in station_lines.get(source, set()):
                issues.append(f"ERROR: {label}: station '{source}' is not on line '{line}'")
                ok = False
            if ok and line not in station_lines.get(dest, set()):
                issues.append(f"ERROR: {label}: station '{dest}' is not on line '{line}'")
                ok = False
            if isinstance(distance, bool) or not isinstance(distance, (int, float)) or distance <= 0:
                issues.append(f"ERROR: {label} has an invalid distance {distance!r}")
                ok = False
            elif distance < MIN_REASONABLE_DISTANCE_M or distance > MAX_REASONABLE_DISTANCE_M:
                issues.append(
                    f"WARNING: {label} distance {distance} m is outside the expected range "
                    f"{MIN_REASONABLE_DISTANCE_M}-{MAX_REASONABLE_DISTANCE_M} m"
                )
            key = (frozenset((source, dest)), line)
            if key in duplicate_keys:
                issues.append(f"WARNING: {label} is listed more than once")
            duplicate_keys.add(key)
            if ok:
                adjacency.setdefault(line, {}).setdefault(source, set()).add(dest)
                adjacency[line].setdefault(dest, set()).add(source)
                connected_stations.add(source)
                connected_stations.add(dest)

        # Each line's stations must form one connected segment.
        for line, graph in adjacency.items():
            if not graph:
                continue
            start = next(iter(graph))
            visited = {start}
            queue = deque([start])
            while queue:
                current = queue.popleft()
                for neighbour in graph.get(current, ()):
                    if neighbour not in visited:
                        visited.add(neighbour)
                        queue.append(neighbour)
            if len(visited) != len(graph):
                issues.append(
                    f"WARNING: line '{line}' is split into {len(graph) and 2 if len(visited) < len(graph) else 1} "
                    f"disconnected parts"
                )

        # Stations without any connection cannot be routed.
        for name in station_lines:
            if name not in connected_stations:
                issues.append(f"WARNING: station '{name}' has no connections")

        return issues
