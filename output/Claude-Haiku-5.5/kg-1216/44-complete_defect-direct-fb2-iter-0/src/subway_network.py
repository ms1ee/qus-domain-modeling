"""Subway network management.

Builds the weighted graph from the raw dataset, maps station names to station
numbers, supports data updates (adding lines, modifying stations, updating
distances) and performs data integrity checks.
"""

import copy
from collections import deque

from models import Edge, Graph

# Representative stations of main lines used for coverage checks.
REPRESENTATIVE_STATIONS = {
    "Line 1": ["Pingguoyuan", "Tiananmen East"],
    "Line 2": ["Xizhimen", "Dongzhimen"],
    "Line 4": ["Anheqiao North"],
    "Line 13": ["Huilongguan"],
}

# Plausible range for a single inter-station distance, in meters.
MIN_SEGMENT_DISTANCE = 1
MAX_SEGMENT_DISTANCE = 8000


class SubwayNetwork:
    """Subway network model built from the raw dataset.

    Attributes:
        graph: models.Graph holding the weighted adjacency structure.
        station_to_number: dict mapping station name -> station number.
        number_to_station: dict mapping station number -> station name.
    """

    def __init__(self, data):
        self.raw = copy.deepcopy(data)
        self.graph = Graph()
        self.station_to_number = {}
        self.number_to_station = {}
        self._next_number = 0
        self._build(data)

    # ----- construction ------------------------------------------------------
    def _build(self, data):
        """Populate stations and connections from the dataset."""
        for st in data.get("stations", []):
            self.add_station(st["name"], st.get("lines", []))
        for conn in data.get("connections", []):
            src = self.add_station(conn["source"], [conn["line"]])
            dst = self.add_station(conn["dest"], [conn["line"]])
            self.graph.add_edge(Edge(src, dst, int(conn["distance"]), conn["line"]))

    def add_station(self, name, lines=None):
        """Register a station (if new) and merge in the given lines.

        Returns:
            The station number assigned to ``name``.
        """
        if name not in self.station_to_number:
            number = self._next_number
            self._next_number += 1
            self.station_to_number[name] = number
            self.number_to_station[number] = name
            self.graph.add_vertex(number)
            self.graph.set_station_lines(name, [])
        number = self.station_to_number[name]
        if lines:
            merged = self.graph.get_station_lines(name)
            for line in lines:
                if line not in merged:
                    merged.append(line)
            self.graph.set_station_lines(name, merged)
        return number

    # ----- lookups -----------------------------------------------------------
    def has_station(self, name):
        return name in self.station_to_number

    def number_of(self, name):
        """Return the station number for an exact station name."""
        return self.station_to_number[name]

    def name_of(self, number):
        """Return the station name for a station number."""
        return self.number_to_station[number]

    def station_names(self):
        """Return a sorted list of all station names."""
        return sorted(self.station_to_number.keys())

    def get_station_lines(self, name):
        """Return the list of lines serving a station."""
        return self.graph.get_station_lines(name)

    def line_names(self):
        """Return a sorted list of all line names known to the network."""
        names = set()
        for lines in self.graph.station_lines.values():
            names.update(lines)
        for e in self.graph.edges():
            names.add(e.line)
        return sorted(names)

    def standardize_name(self, raw_name):
        """Map user input to an official station name.

        Matching is whitespace-normalised and case-insensitive.

        Returns:
            The official station name, or None if no station matches.
        """
        if raw_name is None:
            return None
        cleaned = " ".join(str(raw_name).split())
        if not cleaned:
            return None
        if cleaned in self.station_to_number:
            return cleaned
        folded = cleaned.casefold()
        for name in self.station_to_number:
            if name.casefold() == folded:
                return name
        return None

    # ----- data update mechanisms -------------------------------------------
    def add_connection(self, source, dest, distance, line):
        """Add a single connection between two stations.

        Raises:
            ValueError: If the distance is not a positive number.
        """
        if not isinstance(distance, (int, float)) or isinstance(distance, bool) or distance <= 0:
            raise ValueError("distance must be a positive number of meters")
        src = self.add_station(source, [line])
        dst = self.add_station(dest, [line])
        self.graph.add_edge(Edge(src, dst, int(distance), line))

    def add_line(self, line_name, station_names, distances):
        """Add a new line as an ordered sequence of stations.

        Args:
            line_name: Name of the new line (must not already exist).
            station_names: Ordered list of station names on the line.
            distances: List of distances (meters) between consecutive stations.

        Raises:
            ValueError: If the line already exists or inputs are inconsistent.
        """
        if line_name in self.line_names():
            raise ValueError(f"line '{line_name}' already exists")
        if len(station_names) < 2:
            raise ValueError("a line needs at least two stations")
        if len(distances) != len(station_names) - 1:
            raise ValueError("expected one distance per consecutive station pair")
        for i, dist in enumerate(distances):
            self.add_connection(station_names[i], station_names[i + 1], dist, line_name)

    def update_station(self, old_name, new_name=None, lines=None):
        """Rename a station and/or replace its list of lines.

        Raises:
            KeyError: If ``old_name`` does not exist.
            ValueError: If ``new_name`` is already used by another station.
        """
        if old_name not in self.station_to_number:
            raise KeyError(f"station '{old_name}' does not exist")
        target = new_name or old_name
        if target != old_name and target in self.station_to_number:
            raise ValueError(f"station '{target}' already exists")
        number = self.station_to_number.pop(old_name)
        current_lines = self.graph.station_lines.pop(old_name, [])
        self.station_to_number[target] = number
        self.number_to_station[number] = target
        self.graph.station_lines[target] = list(lines) if lines is not None else current_lines

    def update_distance(self, source, dest, distance, line=None):
        """Update the distance of the connection(s) between two stations.

        Args:
            source, dest: Station names.
            distance: New distance in meters (positive).
            line: Optionally restrict the update to a specific line.

        Returns:
            Number of edges updated.

        Raises:
            KeyError: If a station does not exist.
            ValueError: If the distance is not positive.
        """
        if source not in self.station_to_number or dest not in self.station_to_number:
            raise KeyError("both stations must exist")
        if not isinstance(distance, (int, float)) or isinstance(distance, bool) or distance <= 0:
            raise ValueError("distance must be a positive number of meters")
        count = 0
        for e in self.graph.find_edges(self.number_of(source), self.number_of(dest)):
            if line is None or e.line == line:
                e.distance = int(distance)
                count += 1
        return count

    # ----- data integrity ----------------------------------------------------
    def check_integrity(self):
        """Run data integrity checks.

        Checks performed:
          * Coverage: representative stations of main lines are present.
          * Connection integrity: fields present, endpoints declared, no self
            loops or duplicates, endpoints registered on the connection line,
            no isolated stations, each line forms one connected segment.
          * Distance accuracy: distances are integers within a plausible range.

        Returns:
            List of human-readable issue strings (empty if all checks pass).
        """
        issues = []
        raw_stations = self.raw.get("stations", [])
        raw_connections = self.raw.get("connections", [])
        declared = {st.get("name") for st in raw_stations}

        # Coverage of representative stations.
        for line, stations in REPRESENTATIVE_STATIONS.items():
            for name in stations:
                if name not in declared and name not in self.station_to_number:
                    issues.append(f"Representative station '{name}' of {line} is missing")
                elif name in self.station_to_number and line not in self.get_station_lines(name):
                    issues.append(f"Station '{name}' is not registered on {line}")

        # Connection integrity and distance accuracy on raw data.
        seen = set()
        for idx, conn in enumerate(raw_connections):
            required = ("source", "dest", "distance", "line")
            missing = [k for k in required if k not in conn]
            if missing:
                issues.append(f"Connection #{idx} is missing fields: {', '.join(missing)}")
                continue
            src, dst, dist, line = conn["source"], conn["dest"], conn["distance"], conn["line"]
            if src not in declared:
                issues.append(f"Connection #{idx}: station '{src}' is not declared in stations")
            if dst not in declared:
                issues.append(f"Connection #{idx}: station '{dst}' is not declared in stations")
            if src == dst:
                issues.append(f"Connection #{idx}: self-loop at station '{src}'")
            key = (min(src, dst), max(src, dst), line)
            if key in seen:
                issues.append(f"Connection #{idx}: duplicate connection {src} - {dst} on {line}")
            seen.add(key)
            for endpoint in (src, dst):
                if endpoint in self.station_to_number and line not in self.get_station_lines(endpoint):
                    issues.append(
                        f"Station '{endpoint}' is not registered on line '{line}' used by connection #{idx}"
                    )
            if (not isinstance(dist, int) or isinstance(dist, bool)
                    or not (MIN_SEGMENT_DISTANCE <= dist <= MAX_SEGMENT_DISTANCE)):
                issues.append(
                    f"Connection #{idx} ({src} - {dst}): distance {dist!r} is outside the "
                    f"plausible range {MIN_SEGMENT_DISTANCE}-{MAX_SEGMENT_DISTANCE} m"
                )

        # Isolated stations.
        for name, number in self.station_to_number.items():
            if not self.graph.adj(number):
                issues.append(f"Station '{name}' has no connections")

        # Each line should form a single connected segment.
        edges_by_line = {}
        for e in self.graph.edges():
            edges_by_line.setdefault(e.line, []).append(e)
        for line, edges in sorted(edges_by_line.items()):
            adjacency = {}
            for e in edges:
                adjacency.setdefault(e.source, []).append(e.dest)
                adjacency.setdefault(e.dest, []).append(e.source)
            unvisited = set(adjacency.keys())
            components = 0
            while unvisited:
                components += 1
                start = unvisited.pop()
                queue = deque([start])
                while queue:
                    node = queue.popleft()
                    for nxt in adjacency[node]:
                        if nxt in unvisited:
                            unvisited.discard(nxt)
                            queue.append(nxt)
            if components > 1:
                issues.append(
                    f"Line '{line}' splits into {components} disconnected segments; "
                    f"check its connection data"
                )
        return issues
