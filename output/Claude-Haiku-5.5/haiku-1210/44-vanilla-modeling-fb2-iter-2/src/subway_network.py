"""Subway network modeling and data management.

Builds the weighted undirected ``Graph`` from the raw dataset, assigns station
numbers, resolves user-entered station and line names, supports data updates
(adding lines, modifying stations, updating distances) and integrity checks.
"""

import re

from data_loader import DATA_FILE_PATH, load_subway_data
from models import Edge, Graph

# Representative stations of the main lines used for coverage validation.
REPRESENTATIVE_STATIONS = (
    "苹果园",
    "西直门",
    "东直门",
    "雍和宫",
    "国贸",
    "北京站",
    "西单",
    "三元桥",
    "北京南站",
    "宋家庄",
)
MAX_REASONABLE_DISTANCE_METERS = 10000.0

_DIGITS = re.compile(r"\d+")


def normalize_station_name(name):
    """Normalize a station name for lookup: drop whitespace, case and trailing '站'."""
    text = re.sub(r"\s+", "", str(name)).casefold()
    if text.endswith("站"):
        text = text[:-1]
    return text


def _normalize_raw(data):
    """Turn the raw JSON data into clean station and connection lists.

    Stations are merged by name, and every connection endpoint and line is
    guaranteed to be registered on its stations.
    """
    stations = []
    by_name = {}

    def ensure(name, lines=()):
        station = by_name.get(name)
        if station is None:
            station = {"name": name, "lines": []}
            stations.append(station)
            by_name[name] = station
        for line in lines:
            if line and line not in station["lines"]:
                station["lines"].append(line)
        return station

    for item in data.get("stations", []):
        name = str(item["name"]).strip()
        ensure(name, [str(line).strip() for line in item.get("lines", [])])

    connections = []
    for item in data.get("connections", []):
        source = str(item["source"]).strip()
        dest = str(item["dest"]).strip()
        line = str(item["line"]).strip()
        distance = float(item["distance"])
        ensure(source, [line])
        ensure(dest, [line])
        connections.append(
            {"source": source, "dest": dest, "distance": distance, "line": line}
        )
    return stations, connections


class SubwayNetwork:
    """Graph-based model of the Beijing Subway network.

    Attributes:
        station_to_number: dict mapping official station name -> station number.
        number_to_name: dict mapping station number -> official station name.
        graph: The weighted undirected ``Graph``.
        last_check_passed: Result of the most recent integrity check.
    """

    def __init__(self, data=None, source_file=None):
        if data is None:
            self.source_file = source_file or DATA_FILE_PATH
            data = load_subway_data(self.source_file)
        else:
            self.source_file = source_file
        self._stations, self._connections = _normalize_raw(data)
        self.station_to_number = {}
        self.number_to_name = {}
        self.graph = Graph()
        self._name_index = {}
        self.last_check_passed = False
        self._rebuild()

    # ------------------------------------------------------------------
    # Construction
    # ------------------------------------------------------------------
    def _rebuild(self):
        """Rebuild numbering, graph and lookup index from the stored data."""
        self.station_to_number = {}
        self.number_to_name = {}
        graph = Graph()

        for number, station in enumerate(self._stations, start=1):
            name = station["name"]
            self.station_to_number[name] = number
            self.number_to_name[number] = name
            graph.add_node(number)
            graph.set_station_lines(name, station["lines"])

        seen = set()
        for conn in self._connections:
            src = self.station_to_number[conn["source"]]
            dst = self.station_to_number[conn["dest"]]
            if src == dst:
                continue
            key = (min(src, dst), max(src, dst), conn["line"])
            if key in seen:
                continue
            seen.add(key)
            graph.add_edge(Edge(src, dst, conn["distance"], conn["line"]))

        self.graph = graph
        self._name_index = {}
        for name in self.station_to_number:
            self._name_index.setdefault(normalize_station_name(name), name)

    # ------------------------------------------------------------------
    # Queries
    # ------------------------------------------------------------------
    def station_names(self):
        """Return all official station names, sorted."""
        return sorted(self.station_to_number)

    def has_station(self, name):
        """Return True if the exact official station name exists."""
        return name in self.station_to_number

    def resolve_station(self, name):
        """Map a user-entered station name to its official name.

        Returns:
            str or None: The official name, or None if no station matches.
        """
        if name is None:
            return None
        text = str(name).strip()
        if not text:
            return None
        if text in self.station_to_number:
            return text
        return self._name_index.get(normalize_station_name(text))

    def lines(self):
        """Return all line names in the network, sorted."""
        found = set()
        for station in self._stations:
            found.update(station["lines"])
        for conn in self._connections:
            found.add(conn["line"])
        return sorted(found)

    def resolve_line(self, name):
        """Map a user-entered line name (e.g. 'Line 1') to a dataset line name.

        Matching order: exact, case-insensitive, then unique matching digit
        sequence. Returns None if no line matches.
        """
        if not name:
            return None
        target = str(name).strip()
        lines = self.lines()
        if target in lines:
            return target
        for line in lines:
            if line.casefold() == target.casefold():
                return line
        numbers = _DIGITS.findall(target)
        if numbers:
            matches = [line for line in lines if _DIGITS.findall(line) == numbers]
            if len(matches) == 1:
                return matches[0]
        return None

    def station_lines(self, name):
        """Return the lines serving a station (empty list if unknown)."""
        for station in self._stations:
            if station["name"] == name:
                return list(station["lines"])
        return []

    def stations_on_line(self, line):
        """Return the sorted station names that have a connection on ``line``."""
        names = set()
        for conn in self._connections:
            if conn["line"] == line:
                names.add(conn["source"])
                names.add(conn["dest"])
        return sorted(names)

    def transfer_stations(self):
        """Return sorted names of stations served by more than one line."""
        return sorted(s["name"] for s in self._stations if len(s["lines"]) > 1)

    # ------------------------------------------------------------------
    # Data updates
    # ------------------------------------------------------------------
    def _find_station(self, name):
        for station in self._stations:
            if station["name"] == name:
                return station
        return None

    def add_line(self, line_name, station_names, distances):
        """Add a new line through the given ordered stations.

        Args:
            line_name: Name of the new line.
            station_names: Ordered list of station names (new or existing).
            distances: Distances in meters between consecutive stations.

        Raises:
            ValueError: On invalid input or if the line already exists.
        """
        line_name = str(line_name).strip()
        names = [str(n).strip() for n in station_names]
        if not line_name:
            raise ValueError("Line name cannot be empty")
        if line_name in self.lines():
            raise ValueError(f"Line '{line_name}' already exists")
        if len(names) < 2:
            raise ValueError("A line needs at least two stations")
        if len(distances) != len(names) - 1:
            raise ValueError("Number of distances must equal number of stations minus one")
        for distance in distances:
            if distance <= 0:
                raise ValueError("Distances must be positive")

        for name in names:
            station = self._find_station(name)
            if station is None:
                self._stations.append({"name": name, "lines": [line_name]})
            elif line_name not in station["lines"]:
                station["lines"].append(line_name)

        for index, distance in enumerate(distances):
            self._connections.append(
                {
                    "source": names[index],
                    "dest": names[index + 1],
                    "distance": float(distance),
                    "line": line_name,
                }
            )
        self._rebuild()

    def update_station(self, name, new_name=None, lines=None):
        """Modify a station's name and/or its lines.

        Args:
            name: Current official station name.
            new_name: Optional new name.
            lines: Optional replacement list of line names.

        Raises:
            KeyError: If the station does not exist.
            ValueError: If the new name is already used.
        """
        station = self._find_station(name)
        if station is None:
            raise KeyError(f"Station '{name}' does not exist")
        if new_name and new_name != name:
            new_name = str(new_name).strip()
            if self._find_station(new_name) is not None:
                raise ValueError(f"Station '{new_name}' already exists")
            station["name"] = new_name
            for conn in self._connections:
                if conn["source"] == name:
                    conn["source"] = new_name
                if conn["dest"] == name:
                    conn["dest"] = new_name
        if lines is not None:
            station["lines"] = [str(line).strip() for line in lines if str(line).strip()]
        self._rebuild()

    def update_distance(self, source, dest, distance, line=None):
        """Update the distance of an existing connection (either direction).

        Args:
            source: One endpoint station name.
            dest: The other endpoint station name.
            distance: New distance in meters (positive).
            line: Optional line name to restrict the update.

        Raises:
            ValueError: If the distance is not positive.
            KeyError: If no matching connection exists.
        """
        if distance <= 0:
            raise ValueError("Distance must be positive")
        matched = 0
        for conn in self._connections:
            pair_matches = {conn["source"], conn["dest"]} == {source, dest}
            line_matches = line is None or conn["line"] == line
            if pair_matches and line_matches:
                conn["distance"] = float(distance)
                matched += 1
        if matched == 0:
            raise KeyError(f"No connection between '{source}' and '{dest}'")
        self._rebuild()

    # ------------------------------------------------------------------
    # Integrity checks
    # ------------------------------------------------------------------
    def check_integrity(self):
        """Run data integrity checks.

        Returns:
            list[str]: Human-readable issues. An empty list means the check passed.
        """
        issues = []

        for rep in REPRESENTATIVE_STATIONS:
            if rep not in self.station_to_number:
                issues.append(f"Coverage: representative station '{rep}' is missing")
        for line in self.lines():
            count = len(self.stations_on_line(line))
            if count < 2:
                issues.append(f"Coverage: line '{line}' has only {count} station(s)")

        for station in self._stations:
            number = self.station_to_number[station["name"]]
            if not self.graph.neighbors(number):
                issues.append(f"Connection: station '{station['name']}' has no connections")

        for node in self.graph.nodes():
            for edge in self.graph.neighbors(node):
                reverse_found = any(
                    rev.dest == node and rev.line == edge.line and rev.distance == edge.distance
                    for rev in self.graph.neighbors(edge.dest)
                )
                if not reverse_found:
                    issues.append(
                        f"Connection: edge {self.number_to_name[edge.source]} -> "
                        f"{self.number_to_name[edge.dest]} is not bidirectional"
                    )

        conflicts = {}
        for conn in self._connections:
            if not (0 < conn["distance"] <= MAX_REASONABLE_DISTANCE_METERS):
                issues.append(
                    f"Distance: connection {conn['source']} - {conn['dest']} "
                    f"({conn['line']}) has suspicious distance {conn['distance']} m"
                )
            key = (
                frozenset((conn["source"], conn["dest"])),
                conn["line"],
            )
            if key in conflicts and conflicts[key] != conn["distance"]:
                issues.append(
                    f"Distance: conflicting distances for {conn['source']} - "
                    f"{conn['dest']} ({conn['line']})"
                )
            conflicts.setdefault(key, conn["distance"])

        self.last_check_passed = not issues
        return issues
