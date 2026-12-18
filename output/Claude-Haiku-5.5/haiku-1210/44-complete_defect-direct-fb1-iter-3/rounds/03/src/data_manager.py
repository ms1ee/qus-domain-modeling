"""Management of the raw subway dataset: updates and integrity checks."""

import copy
from collections import Counter

# Main lines that must be represented by at least one station in the dataset.
REQUIRED_MAIN_LINES = (
    "Line 1", "Line 2", "Line 4", "Line 5", "Line 6", "Line 8", "Line 10",
    "Line 13", "Line 14", "Line 15", "Changping Line", "Yizhuang Line",
    "Fangshan Line", "Airport Line",
)
# Distances outside this range (meters) are reported as suspicious warnings.
SUSPICIOUS_MIN_DISTANCE = 100
SUSPICIOUS_MAX_DISTANCE = 6000


def _is_positive_int(value):
    return isinstance(value, int) and not isinstance(value, bool) and value > 0


class DataManager:
    """Mutable wrapper around the raw dataset dict (a private deep copy is kept)."""

    def __init__(self, data):
        if not isinstance(data, dict) or "stations" not in data or "connections" not in data:
            raise ValueError("Dataset must contain 'stations' and 'connections'")
        self.data = copy.deepcopy(data)

    def to_dict(self):
        """Return a deep copy of the current dataset."""
        return copy.deepcopy(self.data)

    def _find_station(self, name):
        for station in self.data["stations"]:
            if station.get("name") == name:
                return station
        return None

    def add_line(self, line_name, station_names, distances):
        """Add a new line with its ordered stations and the distances between neighbours.

        Args:
            line_name: name of the new line.
            station_names: ordered list of station names on the line.
            distances: list of positive integer distances (meters); one fewer than stations.
        """
        if not line_name:
            raise ValueError("Line name must not be empty")
        if len(station_names) < 2:
            raise ValueError("A line needs at least two stations")
        if len(distances) != len(station_names) - 1:
            raise ValueError("Number of distances must be one less than number of stations")
        for distance in distances:
            if not _is_positive_int(distance):
                raise ValueError(f"Invalid distance {distance!r}; must be a positive integer")

        for name in station_names:
            station = self._find_station(name)
            if station is None:
                self.data["stations"].append({"name": name, "lines": [line_name]})
            elif line_name not in station["lines"]:
                station["lines"].append(line_name)

        for index, distance in enumerate(distances):
            self.data["connections"].append({
                "source": station_names[index],
                "dest": station_names[index + 1],
                "distance": distance,
                "line": line_name,
            })

    def update_station_lines(self, name, lines):
        """Replace the line list of an existing station."""
        station = self._find_station(name)
        if station is None:
            raise KeyError(f"Station '{name}' does not exist")
        station["lines"] = list(lines)

    def rename_station(self, old_name, new_name):
        """Rename a station and update every connection that references it."""
        if not new_name:
            raise ValueError("New station name must not be empty")
        station = self._find_station(old_name)
        if station is None:
            raise KeyError(f"Station '{old_name}' does not exist")
        if self._find_station(new_name) is not None:
            raise ValueError(f"Station '{new_name}' already exists")
        station["name"] = new_name
        for conn in self.data["connections"]:
            if conn.get("source") == old_name:
                conn["source"] = new_name
            if conn.get("dest") == old_name:
                conn["dest"] = new_name

    def update_distance(self, source, dest, distance, line=None):
        """Update the distance of the connection(s) between two stations.

        Returns the number of connections updated. Raises KeyError if none match.
        """
        if not _is_positive_int(distance):
            raise ValueError(f"Invalid distance {distance!r}; must be a positive integer")
        count = 0
        for conn in self.data["connections"]:
            if {conn.get("source"), conn.get("dest")} == {source, dest} and (line is None or conn.get("line") == line):
                conn["distance"] = distance
                count += 1
        if count == 0:
            raise KeyError(f"No connection between '{source}' and '{dest}'")
        return count

    def check_integrity(self):
        """Run data integrity checks.

        Returns:
            dict with "errors" and "warnings" lists of human-readable messages.
        """
        errors = []
        warnings = []
        stations = self.data["stations"]
        connections = self.data["connections"]

        # Duplicate station names.
        counts = Counter(st.get("name") for st in stations)
        for name, count in counts.items():
            if count > 1:
                errors.append(f"Station '{name}' is defined {count} times")

        station_lines = {}
        for st in stations:
            station_lines.setdefault(st.get("name"), set()).update(st.get("lines", []))
            if not st.get("lines"):
                warnings.append(f"Station '{st.get('name')}' has no line information")

        # Coverage of main lines.
        all_lines = set()
        for lines in station_lines.values():
            all_lines |= lines
        for line in REQUIRED_MAIN_LINES:
            if line not in all_lines:
                errors.append(f"Main line '{line}' has no representative station in the data")

        # Connection integrity and distance accuracy.
        adjacency = {name: [] for name in station_lines}
        for conn in connections:
            src = conn.get("source")
            dst = conn.get("dest")
            distance = conn.get("distance")
            line = conn.get("line")
            if src not in station_lines or dst not in station_lines:
                errors.append(f"Connection {src} -> {dst} references an unknown station")
                continue
            if not _is_positive_int(distance):
                errors.append(f"Connection {src} -> {dst} has an invalid distance {distance!r}")
            elif distance < SUSPICIOUS_MIN_DISTANCE or distance > SUSPICIOUS_MAX_DISTANCE:
                warnings.append(f"Connection {src} -> {dst} has a suspicious distance of {distance} m")
            if line not in station_lines[src] or line not in station_lines[dst]:
                warnings.append(f"Connection {src} -> {dst} on '{line}' is not listed in both stations' lines")
            adjacency[src].append(dst)
            adjacency[dst].append(src)

        # Isolated stations.
        for name, neighbours in adjacency.items():
            if not neighbours:
                warnings.append(f"Station '{name}' has no connections")

        # Connectivity of the network.
        seen = set()
        components = 0
        for name in adjacency:
            if name in seen:
                continue
            components += 1
            stack = [name]
            seen.add(name)
            while stack:
                current = stack.pop()
                for nxt in adjacency[current]:
                    if nxt not in seen:
                        seen.add(nxt)
                        stack.append(nxt)
        if components > 1:
            warnings.append(f"Network is split into {components} disconnected components")

        return {"errors": errors, "warnings": warnings}
