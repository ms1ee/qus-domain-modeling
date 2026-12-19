"""Data management for the Beijing Subway network.

Loads the dataset, builds the station mapping and the graph, resolves user
station names, performs data integrity checks and supports data updates.
"""

import difflib
import json

from data_loader import DATA_FILE_PATH, DataLoadError, load_subway_data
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

# Distances above this value between adjacent stations are reported as suspicious.
MAX_PLAUSIBLE_SEGMENT_METERS = 10000

# Minimum difflib similarity used to match an unknown name to the nearest station.
NAME_MATCH_CUTOFF = 0.6

# Width of zero-padded station numbers (e.g. "0001").
NUMBER_WIDTH = 4


class StationNotFoundError(Exception):
    """Raised when a station name cannot be matched to any known station."""


def normalize_name(raw):
    """Collapse whitespace and strip the surrounding spaces of a station name."""
    return " ".join(str(raw).split())


def _validate_distance(distance):
    """Ensure a distance is a positive number of meters."""
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise ValueError(f"Distance must be a number, got {distance!r}")
    if distance <= 0:
        raise ValueError(f"Distance must be positive, got {distance!r}")


class DataManager:
    """Manages the subway dataset and the graph built from it.

    Attributes:
        data_file: Path of the JSON dataset file.
        data: The raw dataset dict ("stations" and "connections").
        graph: The Graph built from the dataset.
        station_to_number: dict mapping station name to station number.
        number_to_station: dict mapping station number to station name.
    """

    def __init__(self, data_file=DATA_FILE_PATH):
        self.data_file = data_file
        self.data = {"stations": [], "connections": []}
        self.graph = Graph()
        self.station_to_number = {}
        self.number_to_station = {}

    # ------------------------------------------------------------------ loading

    def load(self):
        """Load the dataset from the data file and build the graph."""
        self.data = load_subway_data(self.data_file)
        self.build_graph()

    def build_graph(self):
        """(Re)build the station mapping and the graph from the current data.

        Station numbers are assigned in file order. Each listed connection is
        added as a directed edge. Because subway service runs in both
        directions, a reverse edge is added for every listed connection whose
        reverse direction is not also listed.

        Raises:
            DataLoadError: If two stations share the same name.
        """
        stations = self.data.get("stations", [])
        connections = self.data.get("connections", [])

        self.graph = Graph()
        self.station_to_number = {}
        self.number_to_station = {}

        for index, station in enumerate(stations, start=1):
            name = station["name"]
            if name in self.station_to_number:
                raise DataLoadError(f"Duplicate station name in dataset: {name}")
            number = f"{index:0{NUMBER_WIDTH}d}"
            self.station_to_number[name] = number
            self.number_to_station[number] = name
            self.graph.set_station_lines(name, station.get("lines", []))
            self.graph.add_vertex(number)

        listed_keys = set()
        for conn in connections:
            src = self.station_to_number.get(conn.get("source"))
            dst = self.station_to_number.get(conn.get("dest"))
            if src is None or dst is None:
                continue
            listed_keys.add((conn["source"], conn["dest"], conn["line"]))
            self.graph.add_edge(Edge(src, dst, int(conn["distance"]), conn["line"]))

        for conn in connections:
            src = self.station_to_number.get(conn.get("source"))
            dst = self.station_to_number.get(conn.get("dest"))
            if src is None or dst is None:
                continue
            reverse_key = (conn["dest"], conn["source"], conn["line"])
            if reverse_key not in listed_keys:
                self.graph.add_edge(Edge(dst, src, int(conn["distance"]), conn["line"]))

    # ------------------------------------------------------------ queries

    def number_of(self, name):
        """Return the station number for an official station name."""
        return self.station_to_number[name]

    def name_of(self, number):
        """Return the official station name for a station number."""
        return self.number_to_station[number]

    def station_names(self):
        """Return the sorted list of all station names."""
        return sorted(self.station_to_number)

    def lines_of(self, name):
        """Return the list of lines served by a station name."""
        return list(self.graph.station_lines.get(name, []))

    def all_lines(self):
        """Return the sorted list of all line names present in the dataset."""
        lines = set()
        for station_lines in self.graph.station_lines.values():
            lines.update(station_lines)
        return sorted(lines)

    def resolve_station(self, raw):
        """Standardize a user-entered station name and find the matching station.

        Matching order: exact name, case-insensitive name, name with/without
        the Chinese suffix "站", then the nearest name by string similarity.

        Args:
            raw: The station name as entered by the user.

        Returns:
            str: The official station name.

        Raises:
            StationNotFoundError: If no station is close enough to the input.
        """
        query = normalize_name(raw)
        if not query:
            raise StationNotFoundError(raw)
        if query in self.station_to_number:
            return query

        folded = {name.casefold(): name for name in self.station_to_number}
        key = query.casefold()
        if key in folded:
            return folded[key]

        candidates = [key]
        if key.endswith("站"):
            candidates.append(key[:-1])
        else:
            candidates.append(key + "站")
        for candidate in candidates:
            if candidate in folded:
                return folded[candidate]

        matches = difflib.get_close_matches(key, list(folded), n=1, cutoff=NAME_MATCH_CUTOFF)
        if matches:
            return folded[matches[0]]
        raise StationNotFoundError(raw)

    # ------------------------------------------------------- integrity checks

    def check_integrity(self):
        """Run the data integrity checks.

        Checks performed:
            - coverage of the representative main lines,
            - presence of stations and line assignments,
            - duplicate station names,
            - connection references, line membership and distance validity,
            - bidirectional consistency of connections and distances,
            - connectivity of the network.

        Returns:
            list[str]: Human-readable problem descriptions (empty if no issues).
        """
        issues = []
        stations = self.data.get("stations", [])
        connections = self.data.get("connections", [])

        if not stations:
            issues.append("No stations found in the dataset.")

        names = [station.get("name") for station in stations]
        name_set = set(names)
        if len(name_set) != len(names):
            issues.append("Duplicate station names found in the dataset.")

        # Coverage of main lines.
        served = set()
        for station in stations:
            served.update(station.get("lines", []))
        for line in REQUIRED_MAIN_LINES:
            if line not in served:
                issues.append(f"Coverage: main line '{line}' has no stations in the dataset.")

        for station in stations:
            if not station.get("lines"):
                issues.append(f"Station '{station.get('name')}' is not assigned to any line.")

        # Connection integrity and accuracy.
        lines_by_name = {s.get("name"): set(s.get("lines", [])) for s in stations}
        keys = set()
        pair_distances = {}
        for conn in connections:
            src = conn.get("source")
            dst = conn.get("dest")
            line = conn.get("line")
            if src not in name_set or dst not in name_set:
                issues.append(f"Connection references unknown station: {src} -> {dst}")
                continue
            distance = conn.get("distance")
            if isinstance(distance, bool) or not isinstance(distance, (int, float)) or distance <= 0:
                issues.append(f"Invalid distance for {src} -> {dst}: {distance!r}")
                continue
            if distance > MAX_PLAUSIBLE_SEGMENT_METERS:
                issues.append(f"Suspicious distance for {src} -> {dst}: {distance} m")
            if line not in lines_by_name[src] or line not in lines_by_name[dst]:
                issues.append(f"Line '{line}' is not served by both {src} and {dst}.")
            keys.add((src, dst, line))
            pair_distances.setdefault((src, dst), set()).add(distance)

        for src, dst, line in sorted(keys):
            if (dst, src, line) not in keys:
                issues.append(f"One-way connection (reverse missing): {src} -> {dst} ({line})")

        for (src, dst), distances in sorted(pair_distances.items()):
            reverse = pair_distances.get((dst, src))
            if reverse is not None and reverse != distances:
                issues.append(f"Distance mismatch between {src} and {dst} in the two directions.")

        # Connectivity over the rebuilt graph.
        self.build_graph()
        if stations:
            start = self.station_to_number[names[0]]
            visited = {start}
            stack = [start]
            while stack:
                node = stack.pop()
                for edge in self.graph.adjacent(node):
                    if edge.dest not in visited:
                        visited.add(edge.dest)
                        stack.append(edge.dest)
            for name in names:
                if name in self.station_to_number and self.station_to_number[name] not in visited:
                    issues.append(f"Station '{name}' is not connected to the rest of the network.")
        return issues

    # ---------------------------------------------------------- data updates

    def _find_station(self, name):
        """Return the station dict with the given name, or None."""
        for station in self.data.get("stations", []):
            if station.get("name") == name:
                return station
        return None

    def add_line(self, line_name, station_names, distances):
        """Add a new line with its ordered stations and segment distances.

        Stations that do not exist yet are created; existing stations gain
        the new line.

        Args:
            line_name: Name of the new line.
            station_names: Ordered list of station names along the line.
            distances: Distances in meters between consecutive stations.

        Raises:
            ValueError: If the input is inconsistent.
        """
        line_name = normalize_name(line_name)
        if not line_name:
            raise ValueError("Line name must not be empty.")
        if line_name in self.all_lines():
            raise ValueError(f"Line already exists: {line_name}")
        names = [normalize_name(n) for n in station_names]
        if len(names) < 2:
            raise ValueError("A line needs at least two stations.")
        if len(set(names)) != len(names):
            raise ValueError("Station names on a line must be unique.")
        if len(distances) != len(names) - 1:
            raise ValueError("Number of distances must equal the number of stations minus one.")
        for distance in distances:
            _validate_distance(distance)

        for name in names:
            station = self._find_station(name)
            if station is None:
                self.data.setdefault("stations", []).append({"name": name, "lines": [line_name]})
            elif line_name not in station.get("lines", []):
                station.setdefault("lines", []).append(line_name)

        for index, distance in enumerate(distances):
            self.data.setdefault("connections", []).append(
                {
                    "source": names[index],
                    "dest": names[index + 1],
                    "distance": int(distance),
                    "line": line_name,
                }
            )
        self.build_graph()

    def modify_station(self, name, new_name=None, lines=None):
        """Modify a station's name and/or its served lines.

        Args:
            name: Current official station name.
            new_name: Optional new station name.
            lines: Optional new list of served lines.

        Raises:
            KeyError: If the station does not exist.
            ValueError: If the new name is already used or lines are empty.
        """
        station = self._find_station(name)
        if station is None:
            raise KeyError(f"Unknown station: {name}")
        if lines is not None:
            if not lines:
                raise ValueError("A station must be assigned to at least one line.")
            station["lines"] = list(lines)
        if new_name and new_name != name:
            new_name = normalize_name(new_name)
            if self._find_station(new_name) is not None:
                raise ValueError(f"Station already exists: {new_name}")
            station["name"] = new_name
            for conn in self.data.get("connections", []):
                if conn.get("source") == name:
                    conn["source"] = new_name
                if conn.get("dest") == name:
                    conn["dest"] = new_name
        self.build_graph()

    def update_distance(self, station_a, station_b, distance):
        """Update the distance between two adjacent stations in both directions.

        Args:
            station_a: First station name.
            station_b: Second station name.
            distance: New distance in meters.

        Raises:
            KeyError: If no connection exists between the two stations.
            ValueError: If the distance is invalid.
        """
        _validate_distance(distance)
        a = normalize_name(station_a)
        b = normalize_name(station_b)
        matched = [
            conn
            for conn in self.data.get("connections", [])
            if (conn.get("source"), conn.get("dest")) in ((a, b), (b, a))
        ]
        if not matched:
            raise KeyError(f"No connection between {a} and {b}")
        for conn in matched:
            conn["distance"] = int(distance)
        self.build_graph()

    def save(self, path=None):
        """Write the current dataset to a JSON file.

        Args:
            path: Target file path; defaults to the loaded data file.
        """
        target = path or self.data_file
        with open(target, "w", encoding="utf-8") as handle:
            json.dump(self.data, handle, ensure_ascii=False, indent=2)
