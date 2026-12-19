"""Subway network management: station registry, connections, graph building and data updates."""

import difflib
import re
from collections import deque

from data_loader import DATA_FILE_PATH, load_subway_data
from models import Edge, Graph


# Main lines expected to be covered by the dataset.
MAIN_LINES = (
    "Line 1", "Line 2", "Line 4", "Line 5", "Line 6", "Line 8", "Line 10",
    "Line 13", "Line 14", "Line 15", "Changping Line", "Yizhuang Line",
    "Fangshan Line", "Airport Line",
)

# Plausible range (meters) for a single inter-station distance.
MIN_PLAUSIBLE_DISTANCE_M = 50
MAX_PLAUSIBLE_DISTANCE_M = 10000


def normalize_name(name):
    """Normalize a station name for loose matching (case and punctuation insensitive)."""
    return re.sub(r"[^0-9a-z\u4e00-\u9fff]", "", str(name).lower())


class SubwayNetwork:
    """Holds the station and connection data and the derived weighted graph.

    Station numbers (1-based integers) are assigned by this class and used
    as vertex identifiers in the Graph. Each listed connection produces an
    edge in its listed direction (source -> dest) with its listed distance.
    If the reverse direction (dest -> source, same line) is not listed in the
    dataset, it is added as well, because subway lines run in both directions.
    """

    def __init__(self, data=None):
        self.data_source = DATA_FILE_PATH
        # station name -> list of line names (insertion ordered)
        self.stations = {}
        # list of connection dicts with keys: source, dest, distance, line
        self.connections = []
        self.station_to_number = {}
        self.number_to_station = {}
        self._next_number = 1
        self._normalized = {}
        self.graph = Graph()
        if data is None:
            data = load_subway_data(DATA_FILE_PATH)
        self._load(data)
        self.rebuild()

    # ------------------------------------------------------------------ loading
    def _load(self, data):
        """Populate stations and connections from the dataset dictionary."""
        for item in data.get("stations", []):
            name = str(item["name"]).strip()
            self._ensure_station(name)
            for line in item.get("lines", []):
                self._add_membership(name, str(line).strip())

        for conn in data.get("connections", []):
            source = str(conn["source"]).strip()
            dest = str(conn["dest"]).strip()
            distance = int(conn["distance"])
            line = str(conn["line"]).strip()
            self._add_connection(source, dest, distance, line)

    def _ensure_station(self, name):
        """Register a station name if it is not known yet."""
        if name not in self.stations:
            self.stations[name] = []
            number = self._next_number
            self._next_number += 1
            self.station_to_number[name] = number
            self.number_to_station[number] = name

    def _add_membership(self, name, line):
        """Record that a station is served by a line."""
        self._ensure_station(name)
        if line and line not in self.stations[name]:
            self.stations[name].append(line)

    def _add_connection(self, source, dest, distance, line):
        """Add a connection record (no graph rebuild)."""
        if not source or not dest:
            raise ValueError("Connection endpoints must not be empty")
        if source == dest:
            raise ValueError(f"Connection cannot start and end at '{source}'")
        if distance <= 0:
            raise ValueError("Connection distance must be positive")
        self._add_membership(source, line)
        self._add_membership(dest, line)
        self.connections.append({
            "source": source,
            "dest": dest,
            "distance": int(distance),
            "line": line,
        })

    # -------------------------------------------------------------- graph build
    def rebuild(self):
        """Rebuild the graph and the name index from the current data.

        Pass 1 adds every listed connection exactly as listed (direction and
        distance). Pass 2 adds the reverse edge for each listed connection
        whose reverse (same line) is not listed in the dataset.
        """
        graph = Graph()
        for name, lines in self.stations.items():
            graph.set_station_lines(name, lines)
            graph.add_vertex(self.station_to_number[name])

        listed = set()
        for conn in self.connections:
            key = (conn["source"], conn["dest"], conn["line"])
            if key in listed:
                continue
            listed.add(key)
            graph.add_edge(Edge(
                self.station_to_number[conn["source"]],
                self.station_to_number[conn["dest"]],
                conn["distance"],
                conn["line"],
            ))

        mirrored = set()
        for conn in self.connections:
            src, dst, line = conn["source"], conn["dest"], conn["line"]
            reverse = (dst, src, line)
            if reverse in listed or reverse in mirrored:
                continue
            mirrored.add(reverse)
            graph.add_edge(Edge(
                self.station_to_number[dst],
                self.station_to_number[src],
                conn["distance"],
                line,
            ))

        self.graph = graph
        self._normalized = {normalize_name(n): n for n in self.stations}

    # ---------------------------------------------------------------- queries
    def resolve_station(self, user_input):
        """Standardize a user-entered station name.

        Returns:
            tuple: (official station name, exact_match flag). If the name is
            not an exact or normalized match, the nearest station by string
            similarity is returned with exact_match False.

        Raises:
            ValueError: If the input is empty or the network has no stations.
        """
        text = (user_input or "").strip()
        if not text:
            raise ValueError("Station name cannot be empty")
        if text in self.stations:
            return text, True
        key = normalize_name(text)
        if key in self._normalized:
            return self._normalized[key], True
        if not self._normalized:
            raise ValueError("No stations are available in the network")
        matches = difflib.get_close_matches(key, list(self._normalized.keys()), n=1, cutoff=0.0)
        if not matches:
            raise ValueError(f"Station '{text}' does not exist")
        return self._normalized[matches[0]], False

    def get_station_number(self, name):
        """Return the station number of an official station name."""
        return self.station_to_number[name]

    def get_station_name(self, number):
        """Return the official station name of a station number."""
        return self.number_to_station[number]

    def lines_of(self, name):
        """Return the list of lines serving a station."""
        return list(self.stations[name])

    def is_transfer_station(self, name):
        """Return True if the station is served by more than one line."""
        return len(self.stations.get(name, [])) > 1

    def all_line_names(self):
        """Return a sorted list of all line names in the network."""
        names = set()
        for lines in self.stations.values():
            names.update(lines)
        for conn in self.connections:
            names.add(conn["line"])
        return sorted(names)

    def line_exists(self, line_name):
        """Return True if a line with this name exists in the network."""
        return line_name in self.all_line_names()

    def _require_station(self, name):
        """Return an exact official station name or raise KeyError."""
        if name not in self.stations:
            raise KeyError(f"Station '{name}' is not in the network")
        return name

    # ----------------------------------------------------------- data updates
    def add_line(self, line_name, station_names, distances):
        """Add a new line.

        Args:
            line_name: Name of the new line.
            station_names: Ordered list of station names on the line.
            distances: Distances (meters) between consecutive stations.

        Raises:
            ValueError: If the line already exists or the input is inconsistent.
        """
        line_name = (line_name or "").strip()
        if not line_name:
            raise ValueError("Line name cannot be empty")
        if self.line_exists(line_name):
            raise ValueError(f"Line '{line_name}' already exists")
        names = [str(n).strip() for n in station_names]
        if len(names) < 2:
            raise ValueError("A line needs at least two stations")
        if len(distances) != len(names) - 1:
            raise ValueError("Number of distances must equal number of stations minus one")
        for i, distance in enumerate(distances):
            self._add_connection(names[i], names[i + 1], int(distance), line_name)
        self.rebuild()

    def modify_station(self, old_name, new_name=None, lines=None):
        """Rename a station and/or replace its lines.

        Returns:
            str: The (possibly new) official name of the station.
        """
        old = self._require_station(old_name)
        if new_name is not None and new_name.strip() and new_name.strip() != old:
            new = new_name.strip()
            if new in self.stations:
                raise ValueError(f"Station '{new}' already exists")
            self.stations[new] = self.stations.pop(old)
            number = self.station_to_number.pop(old)
            self.station_to_number[new] = number
            self.number_to_station[number] = new
            for conn in self.connections:
                if conn["source"] == old:
                    conn["source"] = new
                if conn["dest"] == old:
                    conn["dest"] = new
            old = new
        if lines is not None:
            self.stations[old] = [str(line).strip() for line in lines if str(line).strip()]
        self.rebuild()
        return old

    def update_distance(self, station_a, station_b, distance, line=None):
        """Update the distance between two adjacent stations (both listed directions).

        Returns:
            int: Number of connection records updated.

        Raises:
            ValueError: If the distance is not positive or no connection exists.
        """
        a = self._require_station(station_a)
        b = self._require_station(station_b)
        if distance <= 0:
            raise ValueError("Distance must be positive")
        matches = [
            c for c in self.connections
            if {c["source"], c["dest"]} == {a, b} and (line is None or c["line"] == line)
        ]
        if not matches:
            raise ValueError(f"No connection found between '{a}' and '{b}'")
        for conn in matches:
            conn["distance"] = int(distance)
        self.rebuild()
        return len(matches)

    # --------------------------------------------------------- integrity check
    def check_integrity(self):
        """Run data integrity checks.

        Returns:
            list[str]: Human readable problems. An empty list means the data passed.
        """
        issues = []

        if not self.stations:
            issues.append("No stations are defined")
            return issues

        # Line coverage
        for line in MAIN_LINES:
            if not any(line in lines for lines in self.stations.values()):
                issues.append(f"Main line '{line}' has no stations in the dataset")

        # Station data
        for name, lines in self.stations.items():
            if not lines:
                issues.append(f"Station '{name}' is not served by any line")

        # Connection integrity and distance accuracy
        for conn in self.connections:
            src, dst, dist, line = conn["source"], conn["dest"], conn["distance"], conn["line"]
            if src not in self.stations or dst not in self.stations:
                issues.append(f"Connection {src} - {dst} references an unknown station")
                continue
            if dist <= 0:
                issues.append(f"Connection {src} - {dst} has non-positive distance {dist}")
            elif not (MIN_PLAUSIBLE_DISTANCE_M <= dist <= MAX_PLAUSIBLE_DISTANCE_M):
                issues.append(
                    f"Connection {src} - {dst} on {line} has suspicious distance {dist} m"
                )
            if line not in self.stations[src] or line not in self.stations[dst]:
                issues.append(f"Connection {src} - {dst} on {line} is not served by both stations")

        # Connectivity of the network
        start = self.station_to_number[next(iter(self.stations))]
        seen = {start}
        queue = deque([start])
        while queue:
            node = queue.popleft()
            for edge in self.graph.adj(node):
                if edge.dest not in seen:
                    seen.add(edge.dest)
                    queue.append(edge.dest)
        for number, name in self.number_to_station.items():
            if number not in seen:
                issues.append(f"Station '{name}' is not connected to the rest of the network")

        return issues
