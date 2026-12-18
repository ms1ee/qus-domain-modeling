"""Subway network modelling: station registry, lines, connections and data updates."""

import difflib

from models import Edge, Graph

DEFAULT_NETWORK_NAME = "Beijing Subway"
DEFAULT_DATA_SOURCE = "subway_data.json"
DEFAULT_VERSION = "1.0"
FUZZY_MATCH_CUTOFF = 0.6


class UnknownStationError(LookupError):
    """Raised when a station name cannot be matched to any station in the network."""

    def __init__(self, name):
        super().__init__(f"Station '{name}' does not exist")
        self.name = name


def normalize_station_name(name):
    """Normalize a station name for matching: drop whitespace and lowercase it."""
    if name is None:
        return ""
    return "".join(str(name).split()).lower()


class SubwayNetwork:
    """Station, line and connection data of the subway network backed by a Graph.

    Connections are bidirectional: each listed connection is usable in both
    directions (the reverse edge is added unless the data already lists it).
    """

    def __init__(self, data=None, name=DEFAULT_NETWORK_NAME,
                 data_source=DEFAULT_DATA_SOURCE, version=DEFAULT_VERSION):
        """Create a network, optionally loading it from the dataset dictionary.

        Args:
            data: Dict with "stations" and "connections" lists, or None for an empty network.
            name: Network name.
            data_source: Description of the data source.
            version: Data version string.
        """
        self.name = name
        self.data_source = data_source
        self.version = version
        self.graph = Graph()
        self.station_to_number = {}   # official station name -> station number
        self.number_to_station = {}   # station number -> official station name
        self.line_stations = {}       # line name -> ordered list of station names
        self._normalized_index = {}   # normalized name -> official name
        if data is not None:
            self._load(data)

    # ----- loading --------------------------------------------------------
    def _load(self, data):
        for item in data.get("stations", []):
            self.add_station(item["name"], item.get("lines", []))
        connections = data.get("connections", [])
        listed = set()
        for conn in connections:
            listed.add((conn["source"], conn["dest"], conn["line"]))
        for conn in connections:
            src_name = conn["source"]
            dst_name = conn["dest"]
            line = conn["line"]
            distance = conn["distance"]
            src = self.add_station(src_name)
            dst = self.add_station(dst_name)
            self._register_line_stop(line, src_name)
            self._register_line_stop(line, dst_name)
            self.graph.add_edge(Edge(src, dst, distance, line))
            # Connections are bidirectional: add the reverse unless already listed.
            if (dst_name, src_name, line) not in listed:
                self.graph.add_edge(Edge(dst, src, distance, line))

    def _register_line_stop(self, line, station_name):
        stops = self.line_stations.setdefault(line, [])
        if station_name not in stops:
            stops.append(station_name)

    # ----- station data --------------------------------------------------
    def add_station(self, name, lines=()):
        """Add a station (or merge lines into an existing one) and return its number."""
        if not name or not str(name).strip():
            raise ValueError("Station name must not be empty")
        name = str(name)
        if name in self.station_to_number:
            number = self.station_to_number[name]
            current = self.graph.get_station_lines(name)
            for line in lines:
                if line not in current:
                    current.append(line)
            self.graph.set_station_lines(name, current)
            return number

        number = len(self.station_to_number)
        self.station_to_number[name] = number
        self.number_to_station[number] = name
        self._normalized_index[normalize_station_name(name)] = name
        self.graph.add_vertex(number)
        self.graph.set_station_lines(name, list(lines))
        return number

    def station_number(self, name):
        """Return the number of an official station name, or None if unknown."""
        return self.station_to_number.get(name)

    def name_of(self, number):
        """Return the official station name for a station number."""
        return self.number_to_station[number]

    def station_names(self):
        """Return all official station names in numbering order."""
        return [self.number_to_station[n] for n in sorted(self.number_to_station)]

    def station_lines(self, name):
        """Return the list of lines serving a station (by official name)."""
        return self.graph.get_station_lines(name)

    def is_transfer_station(self, name):
        """Return True if a station is served by more than one line."""
        return len(self.graph.get_station_lines(name)) > 1

    def line_names(self):
        """Return all line names known to the network, in first-seen order."""
        names = []
        seen = set()
        candidates = list(self.line_stations)
        for lines in self.graph.station_lines.values():
            candidates.extend(lines)
        for line in candidates:
            if line not in seen:
                seen.add(line)
                names.append(line)
        return names

    def line_station_names(self, line):
        """Return the ordered station names registered for a line."""
        return list(self.line_stations.get(line, []))

    def resolve_station(self, user_input):
        """Match user input to an official station name.

        Returns:
            tuple: (official name, fuzzy_matched flag). fuzzy_matched is True when
                the input was not an exact (normalized) match and the nearest
                station was used instead.

        Raises:
            UnknownStationError: If no station is close enough to the input.
        """
        text = normalize_station_name(user_input)
        if not text:
            raise UnknownStationError(user_input)
        if text in self._normalized_index:
            return self._normalized_index[text], False
        matches = difflib.get_close_matches(
            text, list(self._normalized_index), n=1, cutoff=FUZZY_MATCH_CUTOFF)
        if matches:
            return self._normalized_index[matches[0]], True
        raise UnknownStationError(user_input)

    # ----- data updates --------------------------------------------------
    def add_line(self, line_name, station_names, distances):
        """Add a new bidirectional line.

        Args:
            line_name: Name of the new line.
            station_names: Ordered list of station names on the line.
            distances: Distances in meters between consecutive stations
                (length must be len(station_names) - 1).

        Raises:
            ValueError: On duplicate line, invalid stations or distances.
        """
        if not line_name or not str(line_name).strip():
            raise ValueError("Line name must not be empty")
        if line_name in self.line_names():
            raise ValueError(f"Line '{line_name}' already exists")
        if len(station_names) < 2:
            raise ValueError("A line needs at least two stations")
        if len(set(station_names)) != len(station_names):
            raise ValueError("A line cannot contain the same station twice")
        if len(distances) != len(station_names) - 1:
            raise ValueError("Expected one distance per consecutive station pair")
        for distance in distances:
            if isinstance(distance, bool) or not isinstance(distance, (int, float)) or distance <= 0:
                raise ValueError("Distances must be positive numbers")

        numbers = [self.add_station(name, [line_name]) for name in station_names]
        for name in station_names:
            self._register_line_stop(line_name, name)
        for i, distance in enumerate(distances):
            a, b = numbers[i], numbers[i + 1]
            self.graph.add_edge(Edge(a, b, distance, line_name))
            self.graph.add_edge(Edge(b, a, distance, line_name))

    def modify_station(self, old_name, new_name=None, lines=None):
        """Rename a station and/or replace its list of lines.

        Returns:
            str: The official name of the station after modification.

        Raises:
            UnknownStationError: If old_name does not exist.
            ValueError: If new_name is already used by another station.
        """
        if old_name not in self.station_to_number:
            raise UnknownStationError(old_name)
        number = self.station_to_number[old_name]
        current_name = old_name

        if new_name and new_name != old_name:
            if new_name in self.station_to_number:
                raise ValueError(f"Station '{new_name}' already exists")
            self.graph.station_lines[new_name] = self.graph.station_lines.pop(old_name)
            del self.station_to_number[old_name]
            self.station_to_number[new_name] = number
            self.number_to_station[number] = new_name
            self._normalized_index.pop(normalize_station_name(old_name), None)
            self._normalized_index[normalize_station_name(new_name)] = new_name
            for stops in self.line_stations.values():
                for i, stop in enumerate(stops):
                    if stop == old_name:
                        stops[i] = new_name
            current_name = new_name

        if lines is not None:
            self.graph.set_station_lines(current_name, lines)
        return current_name

    def update_distance(self, src_name, dst_name, distance):
        """Update the distance between two directly connected stations (both directions).

        Returns:
            int: Number of edges updated.

        Raises:
            UnknownStationError: If a station name is unknown.
            ValueError: If the stations are not directly connected or distance is invalid.
        """
        if src_name not in self.station_to_number:
            raise UnknownStationError(src_name)
        if dst_name not in self.station_to_number:
            raise UnknownStationError(dst_name)
        if isinstance(distance, bool) or not isinstance(distance, (int, float)) or distance <= 0:
            raise ValueError("Distance must be a positive number")
        a = self.station_to_number[src_name]
        b = self.station_to_number[dst_name]
        edges = self.graph.find_edges(a, b) + self.graph.find_edges(b, a)
        if not edges:
            raise ValueError(f"No direct connection between '{src_name}' and '{dst_name}'")
        for edge in edges:
            edge.distance = distance
        return len(edges)
