"""Subway network model: station numbering, line bookkeeping and data maintenance."""

import difflib

from models import Edge, Graph


class SubwayNetwork:
    """Holds the station mapping, the weighted graph and line information.

    Attributes:
        station_to_number: dict mapping station name -> station number.
        number_to_station: list mapping station number -> station name.
        graph: the weighted undirected Graph.
        line_names: ordered list of all line names.
        line_stations: dict mapping line name -> ordered list of station names.
    """

    def __init__(self):
        self.station_to_number = {}
        self.number_to_station = []
        self.graph = Graph()
        self.line_names = []
        self.line_stations = {}

    # ----- construction ---------------------------------------------------
    @classmethod
    def from_data(cls, data):
        """Build a network from the dict returned by ``load_subway_data``."""
        network = cls()
        for record in data.get("stations", []):
            network.add_station(record["name"], record.get("lines", []))
        for conn in data.get("connections", []):
            network.add_connection(conn["source"], conn["dest"],
                                   conn["distance"], conn["line"])
        return network

    # ----- internal helpers -----------------------------------------------
    def _register_line(self, line):
        if line not in self.line_stations:
            self.line_stations[line] = []
            self.line_names.append(line)

    def _attach(self, station_name, line):
        self._register_line(line)
        members = self.line_stations[line]
        if station_name not in members:
            members.append(station_name)

    # ----- station and connection management ------------------------------
    def add_station(self, name, lines=()):
        """Add a station (or merge lines into an existing one).

        Returns:
            The station number of the station.
        """
        name = str(name).strip()
        if not name:
            raise ValueError("station name must not be empty")
        if name not in self.station_to_number:
            number = len(self.number_to_station)
            self.station_to_number[name] = number
            self.number_to_station.append(name)
            self.graph.add_vertex(number)
            self.graph.set_station_lines(name, [])
        station_lines = self.graph.station_lines[name]
        for line in lines:
            if line not in station_lines:
                station_lines.append(line)
            self._attach(name, line)
        return self.station_to_number[name]

    def add_connection(self, source, dest, distance, line):
        """Add a direct connection between two adjacent stations.

        Unknown stations are created automatically.

        Raises:
            ValueError: if the distance is not a positive number.
        """
        distance = int(distance)
        if distance <= 0:
            raise ValueError("distance must be a positive number of meters")
        a = self.add_station(source, [line])
        b = self.add_station(dest, [line])
        self.graph.add_edge(Edge(a, b, distance, line))

    def update_distance(self, station_a, station_b, distance, line=None):
        """Update the distance between two adjacent stations.

        Returns:
            The number of edges updated.

        Raises:
            KeyError: if the stations are unknown or not directly connected.
        """
        a = self.get_number(station_a)
        b = self.get_number(station_b)
        distance = int(distance)
        if distance <= 0:
            raise ValueError("distance must be a positive number of meters")
        updated = 0
        for edge in self.graph.edges_between(a, b):
            if line is None or edge.line == line:
                edge.distance = distance
                updated += 1
        if updated == 0:
            raise KeyError(f"no connection between '{station_a}' and '{station_b}'")
        return updated

    def add_line(self, line_name, station_names, distances):
        """Add a new line made of consecutive stations.

        Args:
            line_name: name of the new line.
            station_names: ordered station names along the line.
            distances: distances in meters between consecutive stations.

        Raises:
            ValueError: if the line exists or the arguments are inconsistent.
        """
        line_name = str(line_name).strip()
        if line_name in self.line_stations:
            raise ValueError(f"line '{line_name}' already exists")
        if len(station_names) < 2:
            raise ValueError("a line needs at least two stations")
        if len(distances) != len(station_names) - 1:
            raise ValueError("need exactly one distance per consecutive station pair")
        self._register_line(line_name)
        for a, b, d in zip(station_names[:-1], station_names[1:], distances):
            self.add_connection(a, b, d, line_name)

    def modify_station(self, old_name, new_name=None, lines=None):
        """Rename a station and/or replace its lines.

        Returns:
            The (possibly new) canonical station name.

        Raises:
            KeyError: if ``old_name`` is unknown.
            ValueError: if ``new_name`` already exists.
        """
        number = self.get_number(old_name)
        current = self.number_to_station[number]

        if new_name is not None:
            new_name = str(new_name).strip()
            if new_name and new_name != current:
                if new_name in self.station_to_number:
                    raise ValueError(f"station '{new_name}' already exists")
                del self.station_to_number[current]
                self.station_to_number[new_name] = number
                self.number_to_station[number] = new_name
                self.graph.station_lines[new_name] = self.graph.station_lines.pop(current, [])
                for line in self.line_names:
                    members = self.line_stations[line]
                    self.line_stations[line] = [new_name if s == current else s for s in members]
                current = new_name

        if lines is not None:
            old_lines = list(self.graph.station_lines.get(current, []))
            new_lines = list(dict.fromkeys(lines))
            for line in old_lines:
                if line not in new_lines and line in self.line_stations:
                    members = self.line_stations[line]
                    if current in members:
                        members.remove(current)
            self.graph.set_station_lines(current, new_lines)
            for line in new_lines:
                self._attach(current, line)
        return current

    # ----- lookup helpers -------------------------------------------------
    def get_number(self, name):
        """Return the station number for ``name``.

        Raises:
            KeyError: if the station is unknown.
        """
        if name not in self.station_to_number:
            raise KeyError(f"unknown station '{name}'")
        return self.station_to_number[name]

    def get_name(self, number):
        """Return the station name for ``number``."""
        return self.number_to_station[number]

    def find_station(self, name):
        """Standardize a user-entered station name.

        Returns:
            The official station name, or None if no match exists.
        """
        if not name:
            return None
        key = name.strip()
        if key in self.station_to_number:
            return key
        if key.endswith("站") and key[:-1] in self.station_to_number:
            return key[:-1]
        lowered = key.lower()
        for official in self.station_to_number:
            if official.lower() == lowered:
                return official
        return None

    def suggest_stations(self, name, limit=3):
        """Return up to ``limit`` official station names similar to ``name``."""
        return difflib.get_close_matches(
            str(name).strip(), list(self.station_to_number.keys()), n=limit, cutoff=0.5)

    def resolve_line(self, name):
        """Return the canonical line name matching ``name``, or None."""
        if not name:
            return None
        key = name.strip()
        if key in self.line_stations:
            return key
        lowered = key.lower()
        for line in self.line_names:
            if line.lower() == lowered:
                return line
        return None
