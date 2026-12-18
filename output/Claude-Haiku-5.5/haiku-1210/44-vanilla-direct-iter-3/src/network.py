"""Subway network model: station registry, lines, connections and data updates."""
from models import Edge, Graph


class NetworkError(Exception):
    """Raised when a network operation is invalid."""


def _lookup_key(name):
    """Normalize a station name for lenient lookup.

    Removes whitespace, ignores case and a trailing "站" suffix so that
    user input such as "西直门站" or "xizhimen" style variants can be matched
    against official names.
    """
    text = "".join(str(name).split()).lower()
    if len(text) > 1 and text.endswith("站"):
        text = text[:-1]
    return text


class SubwayNetwork:
    """Subway network built from station and connection data.

    Attributes:
        graph: Graph whose nodes are station numbers.
        station_to_number: dict mapping official station name -> number.
        number_to_station: list mapping number -> official station name.
        connections: list of dicts {source, dest, distance, line} (names).
        lines: dict mapping line name -> list of station names on that line.
    """

    def __init__(self):
        self.graph = Graph()
        self.station_to_number = {}
        self.number_to_station = []
        self.connections = []
        self.lines = {}
        self._lookup = {}

    # ----- construction -----
    @classmethod
    def from_data(cls, data):
        """Build a network from the dict loaded from subway_data.json."""
        network = cls()
        for station in data.get("stations", []):
            network.add_station(station["name"], station.get("lines", []))
        for conn in data.get("connections", []):
            network.add_connection(conn["source"], conn["dest"], conn["distance"], conn["line"])
        return network

    # ----- stations -----
    def add_station(self, name, lines=()):
        """Add a station (or merge lines into an existing one) and return its number."""
        name = str(name).strip()
        if not name:
            raise NetworkError("station name cannot be empty")
        if name not in self.station_to_number:
            number = len(self.number_to_station)
            self.station_to_number[name] = number
            self.number_to_station.append(name)
            self.graph.add_node(number)
            self.graph.set_station_lines(name, [])
            self._lookup.setdefault(_lookup_key(name), []).append(name)
        merged = self.graph.get_station_lines(name)
        for line in lines:
            line = str(line).strip()
            if line and line not in merged:
                merged.append(line)
        self.graph.set_station_lines(name, merged)
        return self.station_to_number[name]

    def find_station(self, text):
        """Resolve user input to an official station name, or None if not found."""
        raw = str(text).strip()
        if not raw:
            return None
        if raw in self.station_to_number:
            return raw
        matches = self._lookup.get(_lookup_key(raw), [])
        if len(matches) == 1:
            return matches[0]
        return None

    def number_of(self, name):
        """Return the station number of an official station name."""
        if name not in self.station_to_number:
            raise NetworkError("unknown station %r" % (name,))
        return self.station_to_number[name]

    def station_name(self, number):
        """Return the official station name of a station number."""
        return self.number_to_station[number]

    def get_station_lines(self, name):
        """Return the lines serving a station (copy)."""
        return self.graph.get_station_lines(name)

    def transfer_stations(self):
        """Return sorted names of stations served by more than one line."""
        return sorted(n for n in self.station_to_number if len(self.get_station_lines(n)) > 1)

    def update_station_lines(self, name, lines):
        """Modify the lines serving an existing station."""
        canonical = self.find_station(name)
        if canonical is None:
            raise NetworkError("station %r does not exist" % (name,))
        unique = []
        for line in lines:
            line = str(line).strip()
            if line and line not in unique:
                unique.append(line)
        self.graph.set_station_lines(canonical, unique)

    # ----- connections -----
    def add_connection(self, source, dest, distance, line):
        """Add a bidirectional connection between two stations on a line."""
        source = str(source).strip()
        dest = str(dest).strip()
        line = str(line).strip()
        if isinstance(distance, bool) or not isinstance(distance, (int, float)):
            raise NetworkError("distance must be a number, got %r" % (distance,))
        distance = int(round(distance))
        if source == dest:
            raise NetworkError("a station cannot connect to itself (%r)" % (source,))
        if distance <= 0:
            raise NetworkError("distance must be positive (%s-%s)" % (source, dest))
        u = self.add_station(source)
        v = self.add_station(dest)
        self.graph.add_edge(Edge(u, v, distance, line))
        self.connections.append({"source": source, "dest": dest,
                                 "distance": distance, "line": line})
        line_stations = self.lines.setdefault(line, [])
        for name in (source, dest):
            if name not in line_stations:
                line_stations.append(name)

    def add_line(self, line_name, station_names, distances):
        """Add a new line as an ordered station sequence with segment distances."""
        line_name = str(line_name).strip()
        if not line_name:
            raise NetworkError("line name cannot be empty")
        if line_name in self.lines:
            raise NetworkError("line %r already exists" % (line_name,))
        stations = [str(s).strip() for s in station_names]
        if len(stations) < 2:
            raise NetworkError("a line needs at least two stations")
        if len(distances) != len(stations) - 1:
            raise NetworkError("expected %d distances, got %d"
                               % (len(stations) - 1, len(distances)))
        for name in stations:
            self.add_station(name, [line_name])
        for i, distance in enumerate(distances):
            self.add_connection(stations[i], stations[i + 1], distance, line_name)

    def update_distance(self, source, dest, distance, line=None):
        """Update the distance between two adjacent stations.

        Returns the number of connections updated.
        """
        u_name = self.find_station(source)
        v_name = self.find_station(dest)
        if u_name is None or v_name is None:
            raise NetworkError("unknown station in distance update")
        if isinstance(distance, bool) or not isinstance(distance, (int, float)) or distance <= 0:
            raise NetworkError("distance must be a positive number")
        distance = int(round(distance))
        u = self.number_of(u_name)
        v = self.number_of(v_name)
        edges = [e for e in self.graph.find_edges(u, v) if line is None or e.line == line]
        if not edges:
            raise NetworkError("no connection between %s and %s" % (u_name, v_name))
        for edge in edges:
            edge.distance = distance
        for conn in self.connections:
            if {conn["source"], conn["dest"]} == {u_name, v_name} and (line is None or conn["line"] == line):
                conn["distance"] = distance
        return len(edges)

    # ----- summaries -----
    def all_lines(self):
        """Return a sorted list of every line name known to the network."""
        names = set(self.lines)
        for station in self.station_to_number:
            names.update(self.get_station_lines(station))
        return sorted(names)

    def station_count(self):
        """Return the number of stations."""
        return len(self.number_to_station)

    def connection_count(self):
        """Return the number of connections."""
        return len(self.connections)
