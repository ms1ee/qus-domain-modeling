"""Builds the weighted subway graph from the raw dataset.

Station numbers are assigned here (the Graph itself does not assign them).
"""

from models import Edge, Graph, Station


def _clean_name(value, field):
    """Return a stripped, non-empty string or raise ValueError."""
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"invalid or empty '{field}' value in subway data: {value!r}")
    return value.strip()


class SubwayNetwork:
    """Container bundling the graph with name/number mappings and line information."""

    def __init__(self):
        self.graph = Graph()
        self.station_to_number = {}
        self.number_to_name = {}
        self.stations = {}
        self.line_stations = {}

    def register_station(self, name, lines=()):
        """Register a station (if new) and merge the given lines into it.

        Returns:
            int: The station number of ``name``.
        """
        if name not in self.station_to_number:
            number = len(self.station_to_number)
            self.station_to_number[name] = number
            self.number_to_name[number] = name
            self.stations[name] = Station(number, name)
            self.graph.add_vertex(number)
        station = self.stations[name]
        for line in lines:
            if line not in station.lines:
                station.lines.append(line)
        return self.station_to_number[name]

    def record_line_station(self, line, name):
        """Remember that ``name`` is served by ``line`` (keeps first-seen order)."""
        names = self.line_stations.setdefault(line, [])
        if name not in names:
            names.append(name)

    def number_of(self, name):
        """Return the station number for a station name."""
        return self.station_to_number[name]

    def name_of(self, number):
        """Return the station name for a station number."""
        return self.number_to_name[number]

    def has_station(self, name):
        """Return True if a station with this exact name exists."""
        return name in self.station_to_number

    def station_names(self):
        """Return all station names sorted alphabetically."""
        return sorted(self.station_to_number)

    def lines(self):
        """Return all line names sorted alphabetically."""
        return sorted(self.line_stations)

    def lines_of(self, name):
        """Return the list of lines serving a station."""
        return list(self.stations[name].lines)

    def is_transfer_station(self, name):
        """Return True if the station is an interchange between multiple lines."""
        return self.stations[name].is_transfer_station

    def transfer_stations(self):
        """Return sorted names of all interchange stations."""
        return sorted(name for name, st in self.stations.items() if st.is_transfer_station)

    def finalize(self):
        """Copy station line lists into the graph's station_lines mapping."""
        for name, station in self.stations.items():
            self.graph.set_station_lines(name, station.lines)


def build_network(data):
    """Build a SubwayNetwork from the dataset dictionary.

    Duplicate connections (same unordered station pair on the same line) are
    ignored after the first occurrence.

    Args:
        data: Dict with ``stations`` and ``connections`` lists.

    Raises:
        ValueError: If a record is malformed.
    """
    network = SubwayNetwork()

    for record in data.get("stations", []):
        if not isinstance(record, dict):
            raise ValueError("each station record must be an object")
        name = _clean_name(record.get("name"), "name")
        raw_lines = record.get("lines", [])
        lines = [str(line).strip() for line in raw_lines if str(line).strip()]
        network.register_station(name, lines)

    seen = set()
    for record in data.get("connections", []):
        if not isinstance(record, dict):
            raise ValueError("each connection record must be an object")
        source = _clean_name(record.get("source"), "source")
        dest = _clean_name(record.get("dest"), "dest")
        line = _clean_name(record.get("line"), "line")
        distance = record.get("distance")
        if isinstance(distance, bool) or not isinstance(distance, (int, float)):
            raise ValueError(f"invalid distance for connection {source} -> {dest}: {distance!r}")

        source_no = network.register_station(source, [line])
        dest_no = network.register_station(dest, [line])
        network.record_line_station(line, source)
        network.record_line_station(line, dest)

        key = (frozenset((source, dest)), line)
        if key in seen:
            continue
        seen.add(key)
        network.graph.add_edge(Edge(source_no, dest_no, distance, line))

    network.finalize()
    return network
