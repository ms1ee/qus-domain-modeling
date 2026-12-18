"""Subway network model: station registry, graph construction and data management.

This module converts the station/connection dataset into a Graph whose vertices
are integer station numbers, maintains the station_to_number mapping, and
offers data update and integrity-check operations.
"""

from data_loader import save_subway_data
from models import Edge, Graph

# Main lines that must be represented in the network.
MAIN_LINES = [
    "Line 1", "Line 2", "Line 4", "Line 5", "Line 6", "Line 8", "Line 10",
    "Line 13", "Line 14", "Line 15", "Changping Line", "Yizhuang Line",
    "Fangshan Line", "Airport Line",
]

# Representative stations that must exist for coverage checks.
REPRESENTATIVE_STATIONS = ["Tiananmen East", "Xizhimen", "Dongzhimen", "Fuxingmen"]

# Adjacent-station distances above this value (meters) are flagged as suspicious.
SUSPICIOUS_DISTANCE_M = 10000


def _clean(text):
    """Normalize whitespace in a name or label."""
    return " ".join(str(text).split())


class SubwayNetwork:
    """Subway network built from the dataset.

    Attributes:
        station_to_number: dict mapping official station name -> station number.
        number_to_name: dict mapping station number -> station name.
        graph: The weighted undirected Graph (vertices are station numbers).
        line_stations: dict mapping line name -> ordered list of station names.
    """

    def __init__(self, data=None):
        self.station_to_number = {}
        self.number_to_name = {}
        self.graph = Graph()
        self.line_stations = {}
        self._connections = []
        self._next_number = 0
        if data is not None:
            self.load(data)

    # ----- construction ---------------------------------------------------
    def load(self, data):
        """Populate the network from a dataset dictionary."""
        for station in data.get("stations", []):
            name = _clean(station["name"])
            self._ensure_station(name)
            self.graph.set_station_lines(name, station.get("lines", []))

        for conn in data.get("connections", []):
            self._add_connection(
                _clean(conn["source"]),
                _clean(conn["dest"]),
                int(conn["distance"]),
                _clean(conn["line"]),
                attach_line=False,
            )

    def _ensure_station(self, name):
        """Return the number of a station, registering it if necessary."""
        if not name:
            raise ValueError("station name must not be empty")
        if name in self.station_to_number:
            return self.station_to_number[name]
        number = self._next_number
        self._next_number += 1
        self.station_to_number[name] = number
        self.number_to_name[number] = name
        self.graph.add_node(number)
        if name not in self.graph.station_lines:
            self.graph.set_station_lines(name, [])
        return number

    def _attach_line(self, station_name, line):
        """Make sure a station is listed as being on a line."""
        lines = self.graph.get_station_lines(station_name)
        if line not in lines:
            lines.append(line)
            self.graph.set_station_lines(station_name, lines)

    def _register_line_station(self, line, station_name):
        """Record a station in the ordered station sequence of a line."""
        stations = self.line_stations.setdefault(line, [])
        if station_name not in stations:
            stations.append(station_name)

    def _add_connection(self, src_name, dst_name, distance, line, attach_line):
        """Add a connection between two stations. Returns True if newly added."""
        if src_name == dst_name:
            raise ValueError("connection endpoints must be different stations")
        if not line:
            raise ValueError("connection must name a line")
        if distance <= 0:
            raise ValueError("connection distance must be a positive integer")

        src = self._ensure_station(src_name)
        dst = self._ensure_station(dst_name)
        added = self.graph.add_edge(Edge(src, dst, distance, line))
        if attach_line:
            self._attach_line(src_name, line)
            self._attach_line(dst_name, line)
        if added:
            self._connections.append({
                "source": src_name,
                "dest": dst_name,
                "distance": distance,
                "line": line,
            })
            self._register_line_station(line, src_name)
            self._register_line_station(line, dst_name)
        return added

    # ----- queries --------------------------------------------------------
    def all_station_names(self):
        """Return all official station names, sorted."""
        return sorted(self.station_to_number)

    def all_line_names(self):
        """Return all line names, sorted."""
        return sorted(self.line_stations)

    def has_station(self, name):
        """Return True if the official station name exists."""
        return name in self.station_to_number

    def get_number(self, name):
        """Return the station number for an official station name.

        Raises:
            KeyError: If the station does not exist.
        """
        if name not in self.station_to_number:
            raise KeyError(f"unknown station '{name}'")
        return self.station_to_number[name]

    def get_name(self, number):
        """Return the official station name for a station number."""
        return self.number_to_name[number]

    def get_station_lines(self, name):
        """Return the list of lines serving a station."""
        return self.graph.get_station_lines(name)

    def resolve_station(self, user_text):
        """Map user input to an official station name, or None if it is unknown.

        Matching is tolerant of surrounding/extra whitespace, letter case and a
        trailing Chinese "站" character.
        """
        text = _clean(user_text)
        if not text:
            return None
        if text in self.station_to_number:
            return text
        candidate = text[:-1].rstrip() if text.endswith("站") else text
        if candidate in self.station_to_number:
            return candidate
        lowered = {name.lower(): name for name in self.station_to_number}
        return lowered.get(candidate.lower())

    def resolve_line(self, user_text):
        """Map user input to an official line name, or None if it is unknown."""
        text = _clean(user_text)
        if text in self.line_stations:
            return text
        lowered = {name.lower(): name for name in self.line_stations}
        return lowered.get(text.lower())

    # ----- data updates ---------------------------------------------------
    def add_line(self, line_name, station_names, distances):
        """Add a new line with an ordered station sequence.

        Args:
            line_name: Name of the new line (must not already exist).
            station_names: Ordered station names along the line (at least two).
            distances: Distances in meters between consecutive stations.

        Raises:
            ValueError: If the input is invalid.
        """
        line_name = _clean(line_name)
        if not line_name:
            raise ValueError("line name must not be empty")
        if line_name in self.line_stations:
            raise ValueError(f"line '{line_name}' already exists")
        names = [_clean(n) for n in station_names]
        if len(names) < 2:
            raise ValueError("a line needs at least two stations")
        if len(distances) != len(names) - 1:
            raise ValueError("number of distances must equal number of stations minus one")
        for value in distances:
            if int(value) <= 0:
                raise ValueError("distances must be positive integers")

        for a, b, dist in zip(names, names[1:], distances):
            self._add_connection(a, b, int(dist), line_name, attach_line=True)
        for name in names:
            self._attach_line(name, line_name)
            self._register_line_station(line_name, name)

    def update_station(self, name, new_name=None, lines=None):
        """Modify a station's name and/or its line list.

        Returns:
            str: The (possibly new) official name of the station.

        Raises:
            KeyError: If the station does not exist.
            ValueError: If the new name is already used.
        """
        name = _clean(name)
        if name not in self.station_to_number:
            raise KeyError(f"unknown station '{name}'")

        if lines is not None:
            self.graph.set_station_lines(name, [_clean(line) for line in lines])

        target = name
        if new_name is not None and _clean(new_name) and _clean(new_name) != name:
            target = _clean(new_name)
            if target in self.station_to_number:
                raise ValueError(f"station '{target}' already exists")
            number = self.station_to_number.pop(name)
            self.station_to_number[target] = number
            self.number_to_name[number] = target
            self.graph.station_lines[target] = self.graph.station_lines.pop(name, [])
            for conn in self._connections:
                if conn["source"] == name:
                    conn["source"] = target
                if conn["dest"] == name:
                    conn["dest"] = target
            for stations in self.line_stations.values():
                for index, value in enumerate(stations):
                    if value == name:
                        stations[index] = target
        return target

    def update_distance(self, a, b, distance, line=None):
        """Update the distance between two adjacent stations.

        Returns:
            int: Number of connections updated.

        Raises:
            KeyError: If no matching connection exists.
            ValueError: If the distance is not a positive integer.
        """
        a = _clean(a)
        b = _clean(b)
        distance = int(distance)
        if distance <= 0:
            raise ValueError("distance must be a positive integer")
        if a not in self.station_to_number or b not in self.station_to_number:
            raise KeyError("both stations must exist")
        count = self.graph.update_edge_distance(
            self.station_to_number[a], self.station_to_number[b], distance, line
        )
        if count == 0:
            raise KeyError(f"no connection between '{a}' and '{b}'")
        for conn in self._connections:
            pair = {conn["source"], conn["dest"]} == {a, b}
            if pair and (line is None or conn["line"] == line):
                conn["distance"] = distance
        return count

    # ----- export ---------------------------------------------------------
    def to_data(self):
        """Return the network in the same layout as subway_data.json."""
        stations = [
            {"name": name, "lines": self.graph.get_station_lines(name)}
            for name in sorted(self.station_to_number)
        ]
        connections = [dict(conn) for conn in self._connections]
        return {"stations": stations, "connections": connections}

    def save(self, path):
        """Save the current network to a JSON file."""
        save_subway_data(self.to_data(), path)

    # ----- integrity checks -----------------------------------------------
    def check_data(self):
        """Run data integrity checks.

        Returns:
            list[str]: Human-readable issue descriptions (empty if all checks pass).
        """
        issues = []

        # 1. Coverage of main lines and representative stations.
        for line in MAIN_LINES:
            if len(self.line_stations.get(line, [])) < 2:
                issues.append(f"Coverage: main line '{line}' has fewer than 2 stations")
        for name in REPRESENTATIVE_STATIONS:
            if name not in self.station_to_number:
                issues.append(f"Coverage: representative station '{name}' is missing")

        # 2. Connection integrity.
        for name in sorted(self.station_to_number):
            number = self.station_to_number[name]
            if not self.graph.neighbors(number):
                issues.append(f"Connectivity: station '{name}' has no connections")
            if not self.graph.get_station_lines(name):
                issues.append(f"Connectivity: station '{name}' has no line information")
        for conn in self._connections:
            for end in (conn["source"], conn["dest"]):
                if conn["line"] not in self.graph.get_station_lines(end):
                    issues.append(
                        f"Connectivity: '{end}' is connected on '{conn['line']}' "
                        "but is not listed on that line"
                    )
        for number, edges in self.graph.adj.items():
            for edge in edges:
                if self.graph.get_edge(edge.dest, edge.source, edge.line) is None:
                    issues.append(
                        f"Connectivity: missing reverse edge for "
                        f"'{self.number_to_name[edge.source]}' -> '{self.number_to_name[edge.dest]}'"
                    )

        # 3. Distance accuracy.
        for conn in self._connections:
            dist = conn["distance"]
            pair = f"'{conn['source']}' - '{conn['dest']}'"
            if not isinstance(dist, int) or dist <= 0:
                issues.append(f"Distance: {pair} has an invalid distance {dist!r}")
            elif dist > SUSPICIOUS_DISTANCE_M:
                issues.append(f"Distance: {pair} is {dist} m, which is suspiciously long")

        # 4. Reachability (the network should form one connected component).
        if self.station_to_number:
            start = next(iter(self.number_to_name))
            seen = {start}
            stack = [start]
            while stack:
                current = stack.pop()
                for edge in self.graph.neighbors(current):
                    if edge.dest not in seen:
                        seen.add(edge.dest)
                        stack.append(edge.dest)
            unreachable = [
                self.number_to_name[n] for n in self.number_to_name if n not in seen
            ]
            if unreachable:
                issues.append(
                    f"Connectivity: {len(unreachable)} station(s) unreachable from "
                    f"'{self.number_to_name[start]}'"
                )

        return issues
