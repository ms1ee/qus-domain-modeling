"""Subway network model: station registry, line sequences and the weighted graph.

Station numbers are assigned here (the Graph does not assign them). Station
names are the public identifiers; numbers are used internally by the graph.
"""

import data_loader
from models import Edge, Graph


def _normalize_name(value):
    """Trim a name and collapse internal whitespace; non-strings become ''."""
    if not isinstance(value, str):
        return ""
    return " ".join(value.split())


def _dedupe(values):
    """Remove duplicates from a list while keeping the first occurrence order."""
    result = []
    for value in values:
        if value not in result:
            result.append(value)
    return result


class SubwayNetwork:
    """In-memory model of the Beijing Subway network.

    Attributes:
        data_source: file path of the dataset or "in-memory".
        station_to_number: dict station name -> station number.
        number_to_name: dict station number -> station name.
        graph: Graph instance holding the weighted adjacency lists.
        lines: dict line name -> ordered list of station names on that line.
        undeclared_stations: stations referenced by connections but missing from the station list.
        invalid_connections: connection records that could not be loaded.
    """

    def __init__(self, data=None):
        if data is None:
            data = data_loader.load_subway_data()
            self.data_source = data_loader.DATA_FILE_PATH
        else:
            self.data_source = "in-memory"
        self.station_to_number = {}
        self.number_to_name = {}
        self.graph = Graph()
        self.lines = {}
        self.undeclared_stations = []
        self.invalid_connections = []
        self._lower_index = {}
        self._next_number = 0
        self._build(data)

    # ------------------------------------------------------------------
    # Construction
    # ------------------------------------------------------------------
    def _build(self, data):
        """Populate stations, edges and line sequences from the dataset dict."""
        for station in data.get("stations", []):
            if not isinstance(station, dict):
                continue
            name = _normalize_name(station.get("name"))
            if not name:
                continue
            self._register_station(name, station.get("lines", []))

        for conn in data.get("connections", []):
            if not isinstance(conn, dict):
                self.invalid_connections.append(conn)
                continue
            source = _normalize_name(conn.get("source"))
            dest = _normalize_name(conn.get("dest"))
            line = _normalize_name(conn.get("line"))
            if not source or not dest:
                self.invalid_connections.append(conn)
                continue
            for name in (source, dest):
                if name not in self.station_to_number:
                    self.undeclared_stations.append(name)
                    self._register_station(name, [line] if line else [])
            try:
                self.graph.add_edge(
                    Edge(
                        self.station_to_number[source],
                        self.station_to_number[dest],
                        conn.get("distance"),
                        line,
                    )
                )
            except (TypeError, ValueError):
                self.invalid_connections.append(conn)

        self._derive_lines()

    def _register_station(self, name, lines):
        """Register a station (or merge lines into an existing one) and return its number."""
        if name not in self.station_to_number:
            number = self._next_number
            self._next_number += 1
            self.station_to_number[name] = number
            self.number_to_name[number] = name
            self.graph.add_vertex(number)
            self.graph.set_station_lines(name, [])
            self._lower_index.setdefault(name.lower(), name)
        current = self.graph.station_lines[name]
        for line in lines or []:
            line = _normalize_name(line)
            if line and line not in current:
                current.append(line)
        return self.station_to_number[name]

    @staticmethod
    def _order_line(names, neighbours):
        """Order the stations of one line by walking its connection chain."""
        if not names:
            return []
        ends = [name for name in names if len(set(neighbours.get(name, []))) <= 1]
        start = ends[0] if ends else names[0]
        ordered = [start]
        seen = {start}
        current = start
        while True:
            following = None
            for candidate in neighbours.get(current, []):
                if candidate not in seen:
                    following = candidate
                    break
            if following is None:
                break
            ordered.append(following)
            seen.add(following)
            current = following
        for name in names:
            if name not in seen:
                ordered.append(name)
                seen.add(name)
        return ordered

    def _derive_lines(self):
        """Recompute the ordered station sequence of every line."""
        members = {}
        for name in self.station_to_number:
            for line in self.graph.station_lines[name]:
                members.setdefault(line, [])
                if name not in members[line]:
                    members[line].append(name)

        neighbours = {}
        for number in self.graph.vertices():
            name = self.number_to_name[number]
            for edge in self.graph.neighbors(number):
                line = edge.line
                members.setdefault(line, [])
                if name not in members[line]:
                    members[line].append(name)
                neighbours.setdefault(line, {}).setdefault(name, []).append(
                    self.number_to_name[edge.dest]
                )

        self.lines = {
            line: self._order_line(names, neighbours.get(line, {}))
            for line, names in members.items()
        }

    def _rebuild_lower_index(self):
        """Rebuild the case-insensitive station name index."""
        self._lower_index = {}
        for name in self.station_to_number:
            self._lower_index.setdefault(name.lower(), name)

    # ------------------------------------------------------------------
    # Lookup helpers
    # ------------------------------------------------------------------
    def resolve_station_name(self, name):
        """Return the official station name for user input, or None if it does not exist."""
        cleaned = _normalize_name(name)
        if not cleaned:
            return None
        if cleaned in self.station_to_number:
            return cleaned
        return self._lower_index.get(cleaned.lower())

    def resolve_line_name(self, name):
        """Return the official line name for user input, or None if it does not exist."""
        cleaned = _normalize_name(name)
        if not cleaned:
            return None
        if cleaned in self.lines:
            return cleaned
        for line in self.lines:
            if line.lower() == cleaned.lower():
                return line
        return None

    def has_station(self, name):
        """Return True if the official station name exists."""
        return name in self.station_to_number

    def get_station_number(self, name):
        """Return the station number for an official station name."""
        return self.station_to_number[name]

    def get_station_name(self, number):
        """Return the official station name for a station number."""
        return self.number_to_name[number]

    def get_station_lines(self, name):
        """Return a copy of the list of lines serving a station."""
        return list(self.graph.station_lines[name])

    def is_transfer_station(self, name):
        """Return True if the station is served by more than one line."""
        return len(self.graph.station_lines[name]) > 1

    def station_names(self):
        """Return all official station names."""
        return list(self.station_to_number)

    def line_names(self):
        """Return all line names."""
        return list(self.lines)

    def get_line_stations(self, line):
        """Return the ordered station names of a line (empty list if unknown)."""
        return list(self.lines.get(line, []))

    # ------------------------------------------------------------------
    # Data update operations
    # ------------------------------------------------------------------
    @staticmethod
    def _validate_distance(distance):
        """Ensure a distance is a positive integer number of meters."""
        if isinstance(distance, bool) or not isinstance(distance, (int, float)):
            raise ValueError("distance must be a number of meters")
        if distance <= 0:
            raise ValueError("distance must be positive")

    def add_station(self, name, lines=()):
        """Add a new station that is not yet connected to the network."""
        name = _normalize_name(name)
        if not name:
            raise ValueError("station name must not be empty")
        if name in self.station_to_number:
            raise ValueError(f"Station '{name}' already exists")
        self._register_station(name, list(lines))
        self._derive_lines()

    def add_line(self, line_name, stations, distances):
        """Add a new line through existing stations.

        Args:
            line_name: name of the new line.
            stations: ordered list of existing station names on the line.
            distances: list of positive integer distances (meters), one per consecutive pair.
        """
        line_name = _normalize_name(line_name)
        if not line_name:
            raise ValueError("line name must not be empty")
        if line_name in self.lines:
            raise ValueError(f"Line '{line_name}' already exists")
        stations = [_normalize_name(s) for s in stations]
        if len(stations) < 2:
            raise ValueError("a line needs at least two stations")
        if len(distances) != len(stations) - 1:
            raise ValueError("one distance is required for each pair of consecutive stations")
        for name in stations:
            if not self.has_station(name):
                raise ValueError(f"Station '{name}' does not exist")
        for a, b in zip(stations, stations[1:]):
            if a == b:
                raise ValueError("consecutive stations on a line must differ")
        for distance in distances:
            self._validate_distance(distance)

        new_edges = [
            Edge(
                self.station_to_number[a],
                self.station_to_number[b],
                distance,
                line_name,
            )
            for (a, b), distance in zip(zip(stations, stations[1:]), distances)
        ]
        for edge in new_edges:
            self.graph.add_edge(edge)
        for name in stations:
            current = self.graph.station_lines[name]
            if line_name not in current:
                current.append(line_name)
        self._derive_lines()

    def modify_station(self, name, new_lines=None, new_name=None):
        """Change the lines of a station and/or rename it.

        Renaming keeps the station number, so all connections remain valid.
        """
        name = _normalize_name(name)
        if not self.has_station(name):
            raise KeyError(f"Station '{name}' does not exist")
        current = name
        if new_name is not None:
            new_name = _normalize_name(new_name)
            if not new_name:
                raise ValueError("new station name must not be empty")
            if new_name != name:
                if self.has_station(new_name):
                    raise ValueError(f"Station '{new_name}' already exists")
                number = self.station_to_number.pop(name)
                self.station_to_number[new_name] = number
                self.number_to_name[number] = new_name
                self.graph.station_lines[new_name] = self.graph.station_lines.pop(name)
                current = new_name
                self._rebuild_lower_index()
        if new_lines is not None:
            cleaned = [_normalize_name(line) for line in new_lines]
            self.graph.station_lines[current] = _dedupe([line for line in cleaned if line])
        self._derive_lines()

    def update_distance(self, station_a, station_b, distance, line=None):
        """Update the distance between two directly connected stations.

        Returns the number of connections updated (both directions are updated).
        """
        name_a = self.resolve_station_name(station_a)
        name_b = self.resolve_station_name(station_b)
        if name_a is None or name_b is None:
            raise ValueError("both stations must exist")
        self._validate_distance(distance)
        number_a = self.station_to_number[name_a]
        number_b = self.station_to_number[name_b]

        def matches(edge, target):
            return edge.dest == target and (line is None or edge.line == line)

        count = 0
        for edge in self.graph.neighbors(number_a):
            if matches(edge, number_b):
                edge.distance = distance
                count += 1
        for edge in self.graph.neighbors(number_b):
            if matches(edge, number_a):
                edge.distance = distance
        if count == 0:
            raise ValueError(f"No direct connection between '{name_a}' and '{name_b}'")
        return count

    def to_data(self):
        """Export the network to the dataset dict format (see data_loader)."""
        stations = [
            {"name": name, "lines": list(self.graph.station_lines[name])}
            for name in self.station_to_number
        ]
        connections = []
        for number in self.graph.vertices():
            for edge in self.graph.neighbors(number):
                # Each undirected edge appears twice; keep exactly one orientation.
                if edge.source < edge.dest:
                    connections.append(
                        {
                            "source": self.number_to_name[edge.source],
                            "dest": self.number_to_name[edge.dest],
                            "distance": edge.distance,
                            "line": edge.line,
                        }
                    )
        return {"stations": stations, "connections": connections}
