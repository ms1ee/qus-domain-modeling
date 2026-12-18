"""Subway network modeling: maps station names to numbers and builds the graph."""

from models import Edge, Graph


def _clean_name(name):
    """Normalize whitespace in a station or line name."""
    return " ".join(str(name).split())


class SubwayNetwork:
    """Subway network built from the raw dataset dictionary.

    Attributes:
        station_to_number: Mapping of official station name to station number.
        number_to_station: Reverse mapping of station number to station name.
        graph: The weighted undirected ``Graph`` of the network.
    """

    def __init__(self, data):
        self.station_to_number = {}
        self.number_to_station = {}
        self.graph = Graph()
        self._normalized_names = {}
        self._build(data)

    # ------------------------------------------------------------------ build
    def _register_station(self, name):
        """Return the number of a station, assigning a new number if needed."""
        number = self.station_to_number.get(name)
        if number is None:
            number = len(self.station_to_number)
            self.station_to_number[name] = number
            self.number_to_station[number] = name
            self._normalized_names.setdefault(self._normalize(name), name)
            self.graph.add_vertex(number)
        return number

    def _add_station_line(self, name, line):
        """Associate a line with a station without creating duplicates."""
        lines = self.graph.station_lines.setdefault(name, [])
        if line not in lines:
            lines.append(line)

    def _build(self, data):
        """Populate stations, lines and connections from the dataset."""
        for index, station in enumerate(data.get("stations", [])):
            if not isinstance(station, dict) or "name" not in station:
                raise ValueError(f"Station entry {index} has no 'name' field")
            name = _clean_name(station["name"])
            self._register_station(name)
            self.graph.station_lines.setdefault(name, [])
            for line in station.get("lines", []):
                self._add_station_line(name, _clean_name(line))

        for index, conn in enumerate(data.get("connections", [])):
            try:
                source = _clean_name(conn["source"])
                dest = _clean_name(conn["dest"])
                distance = int(conn["distance"])
                line = _clean_name(conn["line"])
            except (KeyError, TypeError, ValueError) as exc:
                raise ValueError(f"Connection entry {index} is malformed: {exc}") from exc
            source_no = self._register_station(source)
            dest_no = self._register_station(dest)
            self.graph.add_edge(Edge(source_no, dest_no, distance, line))
            self._add_station_line(source, line)
            self._add_station_line(dest, line)

    # ---------------------------------------------------------------- helpers
    @staticmethod
    def _normalize(name):
        """Return a comparison key: whitespace-collapsed and case-insensitive."""
        return _clean_name(name).casefold()

    def standardize_station_name(self, raw_name):
        """Map user input to an official station name.

        Returns:
            The official station name, or None if no station matches.
        """
        if raw_name is None:
            return None
        cleaned = _clean_name(raw_name)
        if not cleaned:
            return None
        if cleaned in self.station_to_number:
            return cleaned
        return self._normalized_names.get(self._normalize(cleaned))

    def has_station(self, name):
        """Return True if the official station name exists."""
        return name in self.station_to_number

    def number_of(self, name):
        """Return the station number for an official station name."""
        return self.station_to_number[name]

    def name_of(self, number):
        """Return the official station name for a station number."""
        return self.number_to_station[number]

    def lines_of(self, name):
        """Return the list of line names serving a station."""
        return self.graph.get_station_lines(name)

    def station_names(self):
        """Return a sorted list of all official station names."""
        return sorted(self.station_to_number.keys())

    def all_lines(self):
        """Return a sorted list of all line names in the network."""
        lines = set()
        for station_lines in self.graph.station_lines.values():
            lines.update(station_lines)
        return sorted(lines)

    def transfer_stations(self):
        """Return a sorted list of stations served by more than one line."""
        return sorted(name for name, lines in self.graph.station_lines.items() if len(lines) > 1)
