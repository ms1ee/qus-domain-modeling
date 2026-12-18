"""Subway network model: stations, lines and connections built on top of Graph."""
from data_loader import load_subway_data
from models import Edge, Graph


def _clean_name(name):
    """Normalise a station or line name (collapse whitespace, reject empty values)."""
    if not isinstance(name, str):
        raise TypeError("Station name must be a string")
    cleaned = " ".join(name.split())
    if not cleaned:
        raise ValueError("Station name cannot be empty")
    return cleaned


def _normalize_key(name):
    """Lookup key used for lenient station name matching."""
    key = "".join(name.split()).lower()
    if key.endswith("站"):
        key = key[:-1]
    return key


def _validate_distance(distance):
    """Validate a distance in meters and return it as an int."""
    if isinstance(distance, bool) or not isinstance(distance, (int, float)) or distance <= 0:
        raise ValueError(f"Invalid distance {distance!r}: must be a positive number of meters")
    return int(distance)


class SubwayNetwork:
    """Subway network: station registry, line membership and weighted graph.

    Attributes:
        station_to_number: dict mapping station names to station numbers.
        number_to_station: list mapping station numbers to station names.
        graph: models.Graph holding the adjacency lists (keyed by station numbers).
        connections: list of connection records (source, dest, distance, line) by name.
        line_stations: dict mapping line names to ordered lists of station names.
    """

    def __init__(self, data=None):
        if data is None:
            data = load_subway_data()
        self.station_to_number = {}
        self.number_to_station = []
        self.graph = Graph()
        self.connections = []
        self.line_stations = {}
        self._norm_index = {}
        self._build(data)

    # ------------------------------------------------------------------ #
    # Construction
    # ------------------------------------------------------------------ #
    def _build(self, data):
        for station in data.get("stations", []):
            self._register_station(station["name"], station.get("lines", []))
        for conn in data.get("connections", []):
            self._add_connection(conn["source"], conn["dest"], int(conn["distance"]), conn["line"])

    def _register_station(self, name, lines=()):
        """Register a station (if new), merge its lines and return its station number."""
        name = _clean_name(name)
        if name not in self.station_to_number:
            number = len(self.number_to_station)
            self.number_to_station.append(name)
            self.station_to_number[name] = number
            self.graph.add_node(number)
            self.graph.set_station_lines(name, [])
            self._norm_index.setdefault(_normalize_key(name), name)

        current = self.graph.get_station_lines(name)
        for line in lines:
            line = str(line).strip()
            if not line:
                continue
            if line not in current:
                current.append(line)
            self._touch_line(line, name)
        self.graph.set_station_lines(name, current)
        return self.station_to_number[name]

    def _touch_line(self, line, station_name):
        """Ensure the station is listed in the line's station sequence."""
        members = self.line_stations.setdefault(line, [])
        if station_name not in members:
            members.append(station_name)

    def _add_connection(self, src, dst, distance, line):
        """Add a bidirectional connection between two stations on a line."""
        src = _clean_name(src)
        dst = _clean_name(dst)
        line = str(line).strip()
        if not line:
            raise ValueError("Connection line cannot be empty")
        a = self._register_station(src, [line])
        b = self._register_station(dst, [line])
        self.graph.add_edge(Edge(a, b, distance, line))
        self.connections.append({"source": src, "dest": dst, "distance": distance, "line": line})

    # ------------------------------------------------------------------ #
    # Queries
    # ------------------------------------------------------------------ #
    def has_station(self, name):
        """Return True if the exact station name exists."""
        return name in self.station_to_number

    def number_of(self, name):
        """Return the station number for an exact station name."""
        return self.station_to_number[name]

    def name_of(self, number):
        """Return the station name for a station number."""
        return self.number_to_station[number]

    def standardize_station_name(self, raw):
        """Map user input to an official station name, or None if no match.

        Matching ignores surrounding/inner whitespace, letter case and a trailing '站'.
        """
        if not isinstance(raw, str):
            return None
        cleaned = " ".join(raw.split())
        if not cleaned:
            return None
        if cleaned in self.station_to_number:
            return cleaned
        return self._norm_index.get(_normalize_key(cleaned))

    def station_lines(self, name):
        """Return the list of lines serving a station (empty list if unknown)."""
        return self.graph.get_station_lines(name)

    def is_transfer_station(self, name):
        """Return True if the station is served by more than one line."""
        return len(self.station_lines(name)) > 1

    def transfer_stations(self):
        """Return a sorted list of transfer station names."""
        return sorted(name for name in self.number_to_station if self.is_transfer_station(name))

    def all_station_names(self):
        """Return a sorted list of all station names."""
        return sorted(self.station_to_number)

    def all_lines(self):
        """Return a sorted list of all line names."""
        return sorted(self.line_stations)

    def line_station_names(self, line):
        """Return a copy of the ordered station names of a line."""
        return list(self.line_stations.get(line, []))

    # ------------------------------------------------------------------ #
    # Data updates
    # ------------------------------------------------------------------ #
    def add_line(self, line, stations, distances):
        """Add a new line.

        Args:
            line: new line name (must not exist yet).
            stations: ordered station names of the line (at least two, unique).
            distances: distances in meters between consecutive stations.

        Returns:
            The cleaned line name.
        """
        line = str(line).strip()
        if not line:
            raise ValueError("Line name cannot be empty")
        if line in self.line_stations:
            raise ValueError(f"Line '{line}' already exists")
        names = [_clean_name(s) for s in stations]
        if len(names) < 2:
            raise ValueError("A line needs at least two stations")
        if len(set(names)) != len(names):
            raise ValueError("Stations of a line must be unique")
        if len(distances) != len(names) - 1:
            raise ValueError("Number of distances must be one less than the number of stations")
        values = [_validate_distance(d) for d in distances]

        self.line_stations[line] = []
        for i, distance in enumerate(values):
            self._add_connection(names[i], names[i + 1], distance, line)
        return line

    def update_distance(self, source, dest, distance, line=None):
        """Update the distance between two directly connected stations.

        Returns the number of connections updated.
        """
        src = self.standardize_station_name(source)
        dst = self.standardize_station_name(dest)
        if src is None or dst is None:
            raise ValueError("Unknown station name")
        new_distance = _validate_distance(distance)

        u = self.number_of(src)
        v = self.number_of(dst)
        count = 0
        for edge in self.graph.edges_between(u, v):
            if line is None or edge.line == line:
                edge.distance = new_distance
                count += 1
        for record in self.connections:
            if {record["source"], record["dest"]} == {src, dst} and (
                line is None or record["line"] == line
            ):
                record["distance"] = new_distance
        if count == 0:
            raise ValueError(f"No connection found between '{src}' and '{dst}'")
        return count

    def update_station(self, name, lines=None, new_name=None):
        """Modify a station's lines and/or rename it. Returns the final station name."""
        old = self.standardize_station_name(name)
        if old is None:
            raise ValueError(f"Station '{name}' does not exist")

        if lines is not None:
            new_lines = []
            for line in lines:
                line = str(line).strip()
                if line and line not in new_lines:
                    new_lines.append(line)
            if not new_lines:
                raise ValueError("A station must belong to at least one line")
            for line in self.station_lines(old):
                members = self.line_stations.get(line, [])
                if line not in new_lines and old in members:
                    members.remove(old)
            self.graph.set_station_lines(old, new_lines)
            for line in new_lines:
                self._touch_line(line, old)

        current = old
        if new_name is not None:
            target = _clean_name(new_name)
            if target != old:
                if target in self.station_to_number:
                    raise ValueError(f"Station '{target}' already exists")
                self._rename_station(old, target)
                current = target
        return current

    def _rename_station(self, old, new):
        number = self.station_to_number.pop(old)
        self.station_to_number[new] = number
        self.number_to_station[number] = new
        self.graph.station_lines[new] = self.graph.station_lines.pop(old)
        for members in self.line_stations.values():
            members[:] = [new if name == old else name for name in members]
        for record in self.connections:
            if record["source"] == old:
                record["source"] = new
            if record["dest"] == old:
                record["dest"] = new
        self._norm_index = {}
        for name in self.number_to_station:
            self._norm_index.setdefault(_normalize_key(name), name)

    def to_dict(self):
        """Export the network in the subway_data.json structure."""
        return {
            "stations": [
                {"name": name, "lines": self.station_lines(name)}
                for name in self.number_to_station
            ],
            "connections": [dict(record) for record in self.connections],
        }
