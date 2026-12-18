"""Data management for the subway network: integrity checks and updates.

``DataManager`` works on the raw JSON-style dict produced by
``data_loader.load_subway_data``. Modifications are made on an internal copy;
call ``save`` to persist them.
"""

import copy

from data_loader import collect_line_names, save_subway_data

# Representative stations that must be present in the data (coverage check).
REPRESENTATIVE_STATIONS = {
    "Line 1": ["Pingguoyuan", "Sihui East"],
    "Line 2": ["Xizhimen", "Dongzhimen"],
    "Line 4": ["Beijing Zoo"],
    "Line 5": ["Songjiazhuang"],
}

# Main lines that must have at least one connection (coverage check).
REQUIRED_LINES = (
    "Line 1", "Line 2", "Line 4", "Line 5", "Line 6", "Line 8", "Line 10",
    "Line 13", "Line 14", "Line 15", "Changping Line", "Yizhuang Line",
    "Fangshan Line", "Airport Line",
)

# Plausible range for distances between adjacent stations (meters).
MIN_PLAUSIBLE_DISTANCE_M = 100
MAX_PLAUSIBLE_DISTANCE_M = 6000


def _is_positive_int(value):
    return isinstance(value, int) and not isinstance(value, bool) and value > 0


class DataManager:
    """Integrity checking and update operations on subway data."""

    def __init__(self, data):
        if not isinstance(data, dict):
            raise TypeError("DataManager expects a dict of subway data")
        self._data = copy.deepcopy(data)
        self._data.setdefault("stations", [])
        self._data.setdefault("connections", [])

    @property
    def data(self):
        """The internal (copied) data dict."""
        return self._data

    def station_names(self):
        """Return all station names in data order."""
        return [station["name"] for station in self._data["stations"]]

    def line_names(self):
        """Return sorted line names present in the data."""
        return collect_line_names(self._data)

    def _find_station(self, name):
        for station in self._data["stations"]:
            if station["name"] == name:
                return station
        return None

    # ------------------------------------------------------------------
    # Data update mechanisms
    # ------------------------------------------------------------------
    def add_line(self, line_name, station_names, distances):
        """Add a new line made of consecutive stations.

        Args:
            line_name: Name of the new line (must not exist yet).
            station_names: Ordered list of station names on the line (>= 2).
                Existing stations are reused and gain the new line.
            distances: Distances in meters between consecutive stations;
                length must be ``len(station_names) - 1``.

        Raises:
            ValueError: If any argument is invalid.
        """
        line_name = (line_name or "").strip()
        if not line_name:
            raise ValueError("Line name must not be empty")
        if line_name in self.line_names():
            raise ValueError(f"Line '{line_name}' already exists")
        stations = [name.strip() for name in station_names]
        if len(stations) < 2:
            raise ValueError("A line needs at least two stations")
        if any(not name for name in stations):
            raise ValueError("Station names must not be empty")
        if len(set(stations)) != len(stations):
            raise ValueError("Station names on a line must be unique")
        if len(distances) != len(stations) - 1:
            raise ValueError("Number of distances must equal number of stations minus one")
        for distance in distances:
            if not _is_positive_int(distance):
                raise ValueError(f"Distance must be a positive integer (meters): {distance!r}")

        for name in stations:
            station = self._find_station(name)
            if station is None:
                self._data["stations"].append({"name": name, "lines": [line_name]})
            elif line_name not in station["lines"]:
                station["lines"].append(line_name)

        for index, distance in enumerate(distances):
            self._data["connections"].append({
                "source": stations[index],
                "dest": stations[index + 1],
                "distance": distance,
                "line": line_name,
            })

    def modify_station(self, old_name, new_name=None, lines=None):
        """Rename a station and/or replace its line list.

        Returns:
            The (possibly new) station name.

        Raises:
            KeyError: If ``old_name`` does not exist.
            ValueError: If the new name already exists or the line list is empty.
        """
        station = self._find_station(old_name)
        if station is None:
            raise KeyError(f"Station '{old_name}' does not exist")

        if new_name is not None:
            new_name = new_name.strip()
            if new_name and new_name != old_name:
                if self._find_station(new_name) is not None:
                    raise ValueError(f"Station '{new_name}' already exists")
                station["name"] = new_name
                for conn in self._data["connections"]:
                    if conn["source"] == old_name:
                        conn["source"] = new_name
                    if conn["dest"] == old_name:
                        conn["dest"] = new_name

        if lines is not None:
            cleaned = [line.strip() for line in lines if line and line.strip()]
            if not cleaned:
                raise ValueError("A station must belong to at least one line")
            station["lines"] = list(dict.fromkeys(cleaned))

        return station["name"]

    def update_distance(self, source, dest, distance, line=None):
        """Update the distance of the connection(s) between two stations.

        Args:
            source: One station name.
            dest: The other station name.
            distance: New distance in meters (positive integer).
            line: Optional line restricting which connection(s) to update.

        Returns:
            Number of connections updated.

        Raises:
            ValueError: If the distance is invalid.
            KeyError: If no matching connection exists.
        """
        if not _is_positive_int(distance):
            raise ValueError("Distance must be a positive integer (meters)")
        updated = 0
        for conn in self._data["connections"]:
            same_pair = {conn["source"], conn["dest"]} == {source, dest}
            if same_pair and (line is None or conn["line"] == line):
                conn["distance"] = distance
                updated += 1
        if updated == 0:
            raise KeyError(f"No connection between '{source}' and '{dest}'")
        return updated

    def save(self, path):
        """Write the current data to a JSON file."""
        save_subway_data(self._data, path)

    # ------------------------------------------------------------------
    # Integrity checks
    # ------------------------------------------------------------------
    def check_integrity(self):
        """Run all integrity checks.

        Checks performed:
            * station coverage (representative stations and required lines);
            * connection integrity (known stations, lines consistent with
              station line lists, no self-loops or duplicates, connectivity);
            * distance accuracy (positive integers within a plausible range).

        Returns:
            A list of human readable issue strings. An empty list means the
            data passed all checks.
        """
        issues = []
        station_lines = {}
        for index, station in enumerate(self._data["stations"]):
            name = station.get("name")
            if not isinstance(name, str) or not name.strip():
                issues.append(f"Station entry #{index} has no valid name")
                continue
            if name in station_lines:
                issues.append(f"Duplicate station '{name}'")
            lines = station.get("lines", [])
            if not lines:
                issues.append(f"Station '{name}' has no line assignment")
            station_lines[name] = set(lines)

        # Coverage: representative stations and required lines.
        for line, stations in REPRESENTATIVE_STATIONS.items():
            for name in stations:
                if name not in station_lines:
                    issues.append(f"Representative station '{name}' of {line} is missing")

        lines_with_connections = set()
        adjacency = {name: set() for name in station_lines}
        seen_pairs = set()
        for index, conn in enumerate(self._data["connections"]):
            src = conn.get("source")
            dst = conn.get("dest")
            line = conn.get("line")
            label = f"Connection #{index} ({src!r} - {dst!r})"
            ok = True
            if src not in station_lines:
                issues.append(f"{label}: unknown source station")
                ok = False
            if dst not in station_lines:
                issues.append(f"{label}: unknown destination station")
                ok = False
            if src is not None and src == dst:
                issues.append(f"{label}: station connects to itself")
                ok = False
            if line not in station_lines.get(src, set()) or line not in station_lines.get(dst, set()):
                issues.append(f"{label}: line '{line}' is not listed for both stations")

            distance = conn.get("distance")
            if not _is_positive_int(distance):
                issues.append(f"{label}: distance must be a positive integer, got {distance!r}")
            elif not (MIN_PLAUSIBLE_DISTANCE_M <= distance <= MAX_PLAUSIBLE_DISTANCE_M):
                issues.append(f"{label}: distance {distance} m is outside the plausible range")

            pair_key = (frozenset((src, dst)), line)
            if pair_key in seen_pairs:
                issues.append(f"{label}: duplicate connection on line '{line}'")
            seen_pairs.add(pair_key)

            if ok:
                adjacency[src].add(dst)
                adjacency[dst].add(src)
                lines_with_connections.add(line)

        for line in REQUIRED_LINES:
            if line not in lines_with_connections:
                issues.append(f"Required line '{line}' has no connections")

        isolated = [name for name, neighbours in adjacency.items() if not neighbours]
        for name in isolated:
            issues.append(f"Station '{name}' has no connections")

        if adjacency:
            start = next(iter(adjacency))
            visited = {start}
            stack = [start]
            while stack:
                current = stack.pop()
                for neighbour in adjacency[current]:
                    if neighbour not in visited:
                        visited.add(neighbour)
                        stack.append(neighbour)
            unreachable = sorted(set(adjacency) - visited)
            if unreachable:
                issues.append(
                    f"{len(unreachable)} station(s) are not connected to the main network, "
                    f"e.g. '{unreachable[0]}'"
                )
        return issues
