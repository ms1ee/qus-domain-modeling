"""Subway network model.

``SubwayNetwork`` owns the station-number mapping (``station_to_number``),
the weighted ``Graph``, the line definitions and the raw connection records.
It also provides the data update operations (add line, modify station,
update distance) and persistence.
"""

from .data_loader import DATA_FILE_PATH, load_subway_data, save_subway_data
from .models import Edge, Graph


class NetworkError(Exception):
    """Base class for network data errors."""


class UnknownStationError(NetworkError):
    """Raised when a station name does not exist in the network."""


def _validate_distance(distance):
    """Ensure distance is a positive number of meters."""
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise NetworkError("Distance must be a number of meters")
    if distance <= 0:
        raise NetworkError("Distance must be greater than zero")
    return distance


class SubwayNetwork:
    """In-memory model of the Beijing Subway network.

    Attributes:
        name:            network name
        data_source:     path of the dataset file
        max_memory_mb:   memory budget for the graph structures
        station_to_number: dict station name -> station number
        number_to_station: dict station number -> station name
        lines:           dict line name -> ordered list of station names
        graph:           Graph instance with adjacency lists
    """

    def __init__(self, name="Beijing Subway", data_source=DATA_FILE_PATH,
                 max_memory_mb=100, data=None):
        self.name = name
        self.data_source = data_source
        self.max_memory_mb = max_memory_mb
        self.station_to_number = {}
        self.number_to_station = {}
        self.lines = {}
        self.graph = Graph()
        self._connections = []
        if data is None:
            data = load_subway_data(data_source)
        self._build(data)

    # ----- construction ------------------------------------------------------
    def _build(self, data):
        """Populate the network from the dataset dictionary."""
        for station in data.get("stations", []):
            self.add_station(station["name"], station.get("lines", []))
        for conn in data.get("connections", []):
            line = str(conn["line"]).strip()
            for name in (conn["source"], conn["dest"]):
                self.add_station(name, [line])
            self.add_connection(conn["source"], conn["dest"], conn["distance"], line)

    @staticmethod
    def _clean_name(name):
        if not isinstance(name, str) or not name.strip():
            raise NetworkError("Station name must be a non-empty string")
        return name.strip()

    def add_station(self, name, lines=()):
        """Add a station (or merge lines into an existing one) and return its number."""
        name = self._clean_name(name)
        if name not in self.station_to_number:
            number = len(self.number_to_station)
            self.station_to_number[name] = number
            self.number_to_station[number] = name
            self.graph.add_vertex(number)
            self.graph.set_station_lines(name, [])
        merged = self.graph.get_station_lines(name)
        for line in lines:
            line = str(line).strip()
            if line and line not in merged:
                merged.append(line)
        self.graph.set_station_lines(name, merged)
        return self.station_to_number[name]

    def _register_line_station(self, line, station_name):
        stations = self.lines.setdefault(line, [])
        if station_name not in stations:
            stations.append(station_name)

    def add_connection(self, source, dest, distance, line):
        """Add a direct connection between two existing stations."""
        source_number = self.get_station_number(source)
        dest_number = self.get_station_number(dest)
        if source_number == dest_number:
            raise NetworkError("A connection must join two different stations")
        distance = _validate_distance(distance)
        line = str(line).strip()
        if not line:
            raise NetworkError("Connection line name must not be empty")

        self.graph.add_edge(Edge(source_number, dest_number, distance, line))
        source_name = self.number_to_station[source_number]
        dest_name = self.number_to_station[dest_number]
        self._connections.append({
            "source": source_name,
            "dest": dest_name,
            "distance": distance,
            "line": line,
        })
        for name in (source_name, dest_name):
            self.add_station(name, [line])
            self._register_line_station(line, name)

    # ----- lookups -----------------------------------------------------------
    def resolve_station_name(self, name):
        """Return the official station name matching ``name``.

        Matching is done on the stripped name, first exactly and then
        case-insensitively. Raises UnknownStationError if nothing matches.
        """
        if not isinstance(name, str):
            raise UnknownStationError("Station name must be text")
        text = name.strip()
        if text in self.station_to_number:
            return text
        folded = text.casefold()
        matches = [n for n in self.station_to_number if n.casefold() == folded]
        if len(matches) == 1 and text:
            return matches[0]
        raise UnknownStationError(
            f"Station '{text}' does not exist, please check the station name"
        )

    def get_station_number(self, name):
        """Return the station number for a (standardised) station name."""
        return self.station_to_number[self.resolve_station_name(name)]

    def station_name(self, number):
        """Return the station name for a station number."""
        return self.number_to_station[number]

    def get_station_lines(self, name):
        """Return the lines serving a station."""
        return self.graph.get_station_lines(self.resolve_station_name(name))

    def is_transfer_station(self, name):
        """Return True if the station is served by more than one line."""
        return len(self.get_station_lines(name)) > 1

    def has_station(self, name):
        try:
            self.resolve_station_name(name)
            return True
        except UnknownStationError:
            return False

    @property
    def station_count(self):
        return len(self.station_to_number)

    def station_names(self):
        """Return all station names sorted alphabetically."""
        return sorted(self.station_to_number)

    def line_names(self):
        """Return all line names in definition order."""
        return list(self.lines)

    def resolve_line_name(self, line):
        """Return the official line name matching ``line`` (case-insensitive)."""
        text = str(line).strip()
        if text in self.lines:
            return text
        folded = text.casefold()
        for name in self.lines:
            if name.casefold() == folded:
                return name
        raise NetworkError(f"Line '{text}' does not exist, please check the line name")

    def line_stations(self, line):
        """Return the ordered station names of a line."""
        return list(self.lines[self.resolve_line_name(line)])

    @property
    def connections(self):
        """Return copies of the raw connection records."""
        return [dict(conn) for conn in self._connections]

    # ----- data update operations -------------------------------------------
    def add_line(self, line_name, station_names, distances):
        """Add a new line through the given ordered stations.

        ``distances`` must contain one distance (meters) per consecutive station pair.
        Unknown stations are created automatically.
        """
        line_name = str(line_name).strip()
        if not line_name:
            raise NetworkError("Line name must not be empty")
        if any(name.casefold() == line_name.casefold() for name in self.lines):
            raise NetworkError(f"Line '{line_name}' already exists")
        stations = [self._clean_name(n) for n in station_names]
        if len(stations) < 2:
            raise NetworkError("A line needs at least two stations")
        if len(distances) != len(stations) - 1:
            raise NetworkError("Exactly one distance is required per consecutive station pair")

        canonical = []
        for name in stations:
            try:
                canonical.append(self.resolve_station_name(name))
            except UnknownStationError:
                self.add_station(name, [line_name])
                canonical.append(name)
        for a, b, d in zip(canonical, canonical[1:], distances):
            self.add_connection(a, b, d, line_name)

    def modify_station(self, old_name, new_name=None, lines=None):
        """Rename a station and/or replace its list of lines.

        Returns the (possibly new) official station name.
        """
        old = self.resolve_station_name(old_name)
        number = self.station_to_number[old]
        final = old

        if new_name is not None and new_name.strip() and new_name.strip() != old:
            new = self._clean_name(new_name)
            if new in self.station_to_number:
                raise NetworkError(f"Station '{new}' already exists")
            del self.station_to_number[old]
            self.station_to_number[new] = number
            self.number_to_station[number] = new
            self.graph.station_lines[new] = self.graph.station_lines.pop(old)
            for conn in self._connections:
                if conn["source"] == old:
                    conn["source"] = new
                if conn["dest"] == old:
                    conn["dest"] = new
            for stations in self.lines.values():
                for index, station in enumerate(stations):
                    if station == old:
                        stations[index] = new
            final = new

        if lines is not None:
            cleaned = [str(line).strip() for line in lines if str(line).strip()]
            self.graph.set_station_lines(final, cleaned)
        return final

    def update_distance(self, a, b, distance, line=None):
        """Update the distance of the direct connection(s) between two stations.

        Returns the number of updated connections.
        """
        source = self.get_station_number(a)
        dest = self.get_station_number(b)
        distance = _validate_distance(distance)
        names = {self.number_to_station[source], self.number_to_station[dest]}

        forward = self.graph.find_edges(source, dest)
        backward = self.graph.find_edges(dest, source)
        if line is not None:
            line = self.resolve_line_name(line)
            forward = [e for e in forward if e.line == line]
            backward = [e for e in backward if e.line == line]
        if not forward:
            raise NetworkError(
                f"No direct connection between '{a}' and '{b}'"
                + (f" on line '{line}'" if line else "")
            )
        for edge in forward + backward:
            edge.distance = float(distance)
        for conn in self._connections:
            if {conn["source"], conn["dest"]} == names and (line is None or conn["line"] == line):
                conn["distance"] = distance
        return len(forward)

    def save(self, path=None):
        """Persist the current network to a JSON dataset file."""
        stations = []
        for number in sorted(self.number_to_station):
            name = self.number_to_station[number]
            stations.append({"name": name, "lines": self.graph.get_station_lines(name)})
        data = {"stations": stations, "connections": self.connections}
        save_subway_data(path or self.data_source, data)
