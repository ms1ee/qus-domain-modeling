"""Subway network construction and station/line management on top of Graph."""

import numbers

from models import Edge, Graph, Line, Station


def validate_distance(distance):
    """Validate a distance value in meters.

    Raises:
        ValueError: If the value is not a positive number.
    """
    if isinstance(distance, bool) or not isinstance(distance, numbers.Real):
        raise ValueError(f"Distance must be a number, got {distance!r}")
    if distance <= 0:
        raise ValueError(f"Distance must be positive, got {distance!r}")
    return distance


class SubwayNetwork:
    """Holds the station mapping, the weighted undirected graph and the raw connection records.

    Attributes:
        station_to_number: dict mapping station name to station number.
        number_to_station: dict mapping station number to station name.
        graph: The Graph instance with adjacency lists.
        station_order: Station names in insertion order.
        connections: List of connection records (dicts) mirroring the dataset.
        load_warnings: Messages about data that could not be loaded.
    """

    NUMBER_PREFIX = "S"

    def __init__(self):
        self.station_to_number = {}
        self.number_to_station = {}
        self.graph = Graph()
        self.station_order = []
        self.connections = []
        self.load_warnings = []
        self._name_index = {}

    @staticmethod
    def normalize(name):
        """Normalize a station or line name for tolerant comparison."""
        return " ".join(str(name).split()).casefold()

    @classmethod
    def from_data(cls, data):
        """Build a network from the dataset dictionary.

        Connections referring to unknown stations or with invalid fields are
        skipped and recorded in ``load_warnings``.
        """
        network = cls()
        for station in data.get("stations", []):
            network.add_station(station["name"], station.get("lines", []))
        for conn in data.get("connections", []):
            try:
                network.add_connection(conn["source"], conn["dest"],
                                       conn["distance"], conn["line"])
            except (KeyError, ValueError) as exc:
                network.load_warnings.append(f"Skipped connection {conn!r}: {exc}")
        return network

    # ----- station management -------------------------------------------------

    def add_station(self, name, lines=()):
        """Add a station, or merge lines into an existing station.

        Returns:
            str: The station number.
        """
        name = str(name).strip()
        if not name:
            raise ValueError("Station name must not be empty")
        lines = list(dict.fromkeys(lines))
        if name in self.station_to_number:
            existing = self.graph.get_station_lines(name)
            merged = existing + [line for line in lines if line not in existing]
            self.graph.set_station_lines(name, merged)
            return self.station_to_number[name]

        number = f"{self.NUMBER_PREFIX}{len(self.station_order) + 1:04d}"
        self.station_to_number[name] = number
        self.number_to_station[number] = name
        self.station_order.append(name)
        self._name_index[self.normalize(name)] = name
        self.graph.add_node(number)
        self.graph.set_station_lines(name, lines)
        return number

    def has_station(self, name):
        """Return True if the name (case/space tolerant) denotes a known station."""
        return self.resolve_station_name(name) is not None

    def resolve_station_name(self, raw):
        """Return the canonical station name for user input, or None if unknown."""
        if raw in self.station_to_number:
            return raw
        return self._name_index.get(self.normalize(raw))

    def station_number(self, name):
        """Return the station number for a station name.

        Raises:
            ValueError: If the station is unknown.
        """
        canonical = self.resolve_station_name(name)
        if canonical is None:
            raise ValueError(f"Unknown station '{name}'")
        return self.station_to_number[canonical]

    def station_name(self, number):
        """Return the station name for a station number."""
        return self.number_to_station[number]

    def station_lines(self, name):
        """Return the list of lines serving a station."""
        canonical = self.resolve_station_name(name)
        if canonical is None:
            return []
        return self.graph.get_station_lines(canonical)

    def get_station(self, name):
        """Return a Station object for a station name, or None."""
        canonical = self.resolve_station_name(name)
        if canonical is None:
            return None
        return Station(canonical, self.station_to_number[canonical], self.station_lines(canonical))

    def is_transfer_station(self, name):
        """Return True if the station is served by more than one line."""
        return len(self.station_lines(name)) > 1

    def update_station_lines(self, name, lines):
        """Replace the lines serving an existing station.

        Raises:
            ValueError: If the station is unknown.
        """
        canonical = self.resolve_station_name(name)
        if canonical is None:
            raise ValueError(f"Unknown station '{name}'")
        self.graph.set_station_lines(canonical, list(dict.fromkeys(lines)))

    # ----- connection management ----------------------------------------------

    def add_connection(self, source, dest, distance, line):
        """Add a bidirectional connection between two existing stations.

        Raises:
            ValueError: If a station is unknown, the distance is invalid, or the endpoints coincide.
        """
        a_name = self.resolve_station_name(source)
        b_name = self.resolve_station_name(dest)
        if a_name is None:
            raise ValueError(f"Unknown station '{source}'")
        if b_name is None:
            raise ValueError(f"Unknown station '{dest}'")
        if a_name == b_name:
            raise ValueError("A station cannot be connected to itself")
        distance = validate_distance(distance)
        a = self.station_to_number[a_name]
        b = self.station_to_number[b_name]
        self.graph.add_edge(Edge(a, b, distance, line))
        self.connections.append({"source": a_name, "dest": b_name,
                                 "distance": distance, "line": line})

    def update_distance(self, source, dest, distance, line=None):
        """Update the distance between two stations in the graph and the records.

        Returns:
            int: Number of connections updated.
        """
        a_name = self.resolve_station_name(source)
        b_name = self.resolve_station_name(dest)
        if a_name is None or b_name is None:
            raise ValueError("Both stations must exist before updating a distance")
        distance = validate_distance(distance)
        updated = self.graph.update_edges(self.station_to_number[a_name],
                                          self.station_to_number[b_name], distance, line)
        for record in self.connections:
            pair = {record["source"], record["dest"]}
            if pair == {a_name, b_name} and (line is None or record["line"] == line):
                record["distance"] = distance
        return updated

    # ----- line queries --------------------------------------------------------

    def all_lines(self):
        """Return a sorted list of all line names present in the network."""
        names = set()
        for lines in self.graph.station_lines.values():
            names.update(lines)
        for record in self.connections:
            names.add(record["line"])
        return sorted(names)

    def line_station_names(self, line):
        """Return the set of station names that belong to a line."""
        names = set()
        for name, lines in self.graph.station_lines.items():
            if line in lines:
                names.add(name)
        for record in self.connections:
            if record["line"] == line:
                names.add(record["source"])
                names.add(record["dest"])
        return names

    def get_line(self, line):
        """Return a Line object with the line's stations in sorted order."""
        return Line(line, station_sequence=sorted(self.line_station_names(line)))

    def connected_station_names(self):
        """Return the set of station names that have at least one connection."""
        names = set()
        for record in self.connections:
            names.add(record["source"])
            names.add(record["dest"])
        return names

    def to_data(self):
        """Return the network as a dataset dictionary (same format as subway_data.json)."""
        stations = [{"name": name, "lines": self.station_lines(name)}
                    for name in self.station_order]
        connections = [dict(record) for record in self.connections]
        return {"stations": stations, "connections": connections}
