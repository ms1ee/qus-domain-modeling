"""Subway network data management: station mapping, graph construction and updates."""

from collections import deque

from models import Edge, Graph


class StationNotFoundError(Exception):
    """Raised when a station name does not match any official station."""


class UnknownLineError(ValueError):
    """Raised when a line name does not match any line in the network."""


class SubwayNetwork:
    """Manages the subway network: station numbering, the weighted graph and the raw records.

    Attributes:
        graph: The Graph holding adjacency lists keyed by station number.
        station_to_number: dict station name -> station number.
        number_to_station: dict station number -> station name.
        connections: list of dict records {"source", "dest", "distance", "line"} keyed by names.
    """

    def __init__(self, data=None):
        self.graph = Graph()
        self.station_to_number = {}
        self.number_to_station = {}
        self.connections = []
        self._next_number = 0
        if data is not None:
            self._build(data)

    # ----- construction -------------------------------------------------

    def _build(self, data):
        """Populate the network from the parsed subway dataset."""
        for station in data.get("stations", []):
            name = str(station.get("name", "")).strip()
            if not name:
                continue
            self._ensure_station(name, station.get("lines", []))

        for conn in data.get("connections", []):
            self._add_connection(
                str(conn["source"]).strip(),
                str(conn["dest"]).strip(),
                conn["distance"],
                str(conn["line"]).strip(),
            )

    def _ensure_station(self, name, lines=()):
        """Create the station if needed and merge the given lines into its line list."""
        if name not in self.station_to_number:
            number = self._next_number
            self._next_number += 1
            self.station_to_number[name] = number
            self.number_to_station[number] = name
            self.graph.add_node(number)
            self.graph.set_station_lines(name, [])
        station_lines = self.graph.station_lines[name]
        for line in lines:
            if line and line not in station_lines:
                station_lines.append(line)
        return self.station_to_number[name]

    def _add_connection(self, source, dest, distance, line):
        """Add a bidirectional connection record and its graph edge."""
        u = self._ensure_station(source, [line])
        v = self._ensure_station(dest, [line])
        self.graph.add_edge(Edge(u, v, distance, line))
        self.connections.append({"source": source, "dest": dest, "distance": distance, "line": line})

    # ----- queries ------------------------------------------------------

    def stations(self):
        """Return all station names in numbering order."""
        return list(self.station_to_number.keys())

    def has_station(self, name):
        """Return True if the station exists (exact name)."""
        return name in self.station_to_number

    def resolve_station(self, name):
        """Return the official station name matching the input.

        Matching ignores surrounding whitespace, letter case and inner spaces.

        Raises:
            StationNotFoundError: If no official station matches.
        """
        if not isinstance(name, str):
            raise StationNotFoundError(str(name))
        key = name.strip()
        if key in self.station_to_number:
            return key
        normalized = key.replace(" ", "").casefold()
        matches = [s for s in self.station_to_number if s.replace(" ", "").casefold() == normalized]
        if len(matches) == 1:
            return matches[0]
        raise StationNotFoundError(key)

    def line_names(self):
        """Return the sorted list of all line names in the network."""
        lines = set()
        for station_lines in self.graph.station_lines.values():
            lines.update(station_lines)
        for conn in self.connections:
            lines.add(conn["line"])
        return sorted(lines)

    def resolve_line(self, name):
        """Return the official line name matching the input (case-insensitive).

        Raises:
            UnknownLineError: If no line matches.
        """
        key = str(name).strip().replace(" ", "").casefold()
        for line in self.line_names():
            if line.replace(" ", "").casefold() == key:
                return line
        raise UnknownLineError(f"unknown line '{name}'")

    def station_lines(self, name):
        """Return the lines serving a station."""
        return self.graph.get_station_lines(name)

    def is_transfer_station(self, name):
        """Return True if the station is served by more than one line."""
        return len(self.graph.get_station_lines(name)) > 1

    def line_stations(self, line):
        """Return the names of stations served by the given line, in numbering order."""
        return [name for name in self.station_to_number if line in self.graph.get_station_lines(name)]

    def find_connection(self, a, b, line):
        """Return the connection record between a and b on the line, or None."""
        for record in self.connections:
            if record["line"] == line and {record["source"], record["dest"]} == {a, b}:
                return record
        return None

    def is_connected(self):
        """Return True if every station can be reached from every other station."""
        nodes = self.graph.nodes()
        if not nodes:
            return False
        seen = {nodes[0]}
        queue = deque([nodes[0]])
        while queue:
            node = queue.popleft()
            for edge in self.graph.adj(node):
                if edge.dest not in seen:
                    seen.add(edge.dest)
                    queue.append(edge.dest)
        return len(seen) == len(nodes)

    # ----- updates ------------------------------------------------------

    def add_line(self, line_name, station_names, distances):
        """Add a new line with an ordered station sequence and consecutive distances.

        Args:
            line_name: Name of the new line (must not already exist).
            station_names: Ordered list of station names (at least two).
            distances: Distances in meters between consecutive stations (len = stations - 1).

        Raises:
            ValueError: If the input is inconsistent.
        """
        line = str(line_name).strip()
        if not line:
            raise ValueError("line name must not be empty")
        if line in self.line_names():
            raise ValueError(f"line '{line}' already exists")
        names = [str(n).strip() for n in station_names]
        if len(names) < 2 or any(not n for n in names):
            raise ValueError("a line needs at least two non-empty station names")
        if len(distances) != len(names) - 1:
            raise ValueError("distances must contain one value per consecutive station pair")
        for distance in distances:
            self._validate_distance(distance)

        for name in names:
            self._ensure_station(name, [line])
        for i, distance in enumerate(distances):
            self._add_connection(names[i], names[i + 1], distance, line)

    def modify_station(self, old_name, new_name=None, lines=None):
        """Rename a station and/or replace its list of lines.

        Returns:
            str: The station's (possibly new) name.
        """
        old = self.resolve_station(old_name)
        current = old
        if new_name is not None:
            new = str(new_name).strip()
            if not new:
                raise ValueError("new station name must not be empty")
            if new != old:
                if new in self.station_to_number:
                    raise ValueError(f"station '{new}' already exists")
                number = self.station_to_number.pop(old)
                self.station_to_number[new] = number
                self.number_to_station[number] = new
                self.graph.station_lines[new] = self.graph.station_lines.pop(old, [])
                for record in self.connections:
                    if record["source"] == old:
                        record["source"] = new
                    if record["dest"] == old:
                        record["dest"] = new
                current = new
        if lines is not None:
            cleaned = [str(line).strip() for line in lines if str(line).strip()]
            self.graph.set_station_lines(current, cleaned)
        return current

    def update_distance(self, a, b, line, distance):
        """Update the distance of an existing connection.

        Raises:
            ValueError: If the connection does not exist or the distance is invalid.
        """
        self._validate_distance(distance)
        station_a = self.resolve_station(a)
        station_b = self.resolve_station(b)
        line_name = self.resolve_line(line)
        record = self.find_connection(station_a, station_b, line_name)
        if record is None:
            raise ValueError(f"no connection between '{station_a}' and '{station_b}' on {line_name}")
        u = self.station_to_number[station_a]
        v = self.station_to_number[station_b]
        self.graph.remove_edges(u, v, line_name)
        self.graph.add_edge(Edge(u, v, distance, line_name))
        record["distance"] = distance

    @staticmethod
    def _validate_distance(distance):
        if isinstance(distance, bool) or not isinstance(distance, (int, float)):
            raise ValueError("distance must be a number of meters")
        if distance <= 0:
            raise ValueError("distance must be positive")
