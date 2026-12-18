"""Builds the weighted undirected subway graph from the dataset.

Each station name is mapped to a unique integer number. Each station is one
graph vertex, so interchange stations are naturally shared by their lines.
"""

import re

from models import Edge, Graph, Station


def _normalize_key(text):
    """Normalize a name for lenient matching (case, spaces, hyphens, apostrophes)."""
    return re.sub(r"[\s\-_'\u2019]+", "", str(text)).casefold()


class SubwayNetwork:
    """Subway network model.

    Attributes:
        graph: The weighted undirected ``Graph``.
        station_to_number: Mapping from station name to station number.
        number_to_station: Mapping from station number to station name.
        stations: Mapping from station name to ``Station``.
        lines: Mapping from line name to the list of station names on it.
    """

    def __init__(self):
        self.graph = Graph()
        self.station_to_number = {}
        self.number_to_station = {}
        self.stations = {}
        self.lines = {}
        self._connected_pairs = set()

    @classmethod
    def from_data(cls, data):
        """Create a network from the parsed dataset dictionary."""
        network = cls()
        network.build(data)
        return network

    def _register_station(self, name):
        """Assign a number to a station name and create its vertex."""
        number = len(self.number_to_station)
        self.station_to_number[name] = number
        self.number_to_station[number] = name
        self.stations[name] = Station(station_id=f"ST{number:04d}", number=number, name=name)
        self.graph.add_vertex(number)
        return number

    def build(self, data):
        """Populate the graph from ``data['stations']`` and ``data['connections']``.

        Malformed entries are skipped; duplicate connections are ignored.
        """
        stations_data = data.get("stations", [])
        connections_data = data.get("connections", [])

        merged = {}
        for entry in stations_data:
            if not isinstance(entry, dict):
                continue
            name = str(entry.get("name", "")).strip()
            if not name:
                continue
            lines = merged.setdefault(name, [])
            for line in entry.get("lines", []) or []:
                line = str(line).strip()
                if line and line not in lines:
                    lines.append(line)

        for name, lines in merged.items():
            self._register_station(name)
            self.graph.set_station_lines(name, lines)

        for conn in connections_data:
            if not isinstance(conn, dict):
                continue
            try:
                src = str(conn["source"]).strip()
                dst = str(conn["dest"]).strip()
                line = str(conn["line"]).strip()
                distance = float(conn["distance"])
            except (KeyError, TypeError, ValueError):
                continue
            if not src or not dst or not line or src == dst or distance <= 0:
                continue
            pair = frozenset((src, dst))
            if pair in self._connected_pairs:
                continue

            for name in (src, dst):
                if not self.has_station(name):
                    self._register_station(name)
                station_lines = self.graph.station_lines.setdefault(name, [])
                if line not in station_lines:
                    station_lines.append(line)

            self._connected_pairs.add(pair)
            self.graph.add_edge(
                Edge(self.station_to_number[src], self.station_to_number[dst], distance, line)
            )

            line_stations = self.lines.setdefault(line, [])
            for name in (src, dst):
                if name not in line_stations:
                    line_stations.append(name)

        for name, station in self.stations.items():
            station.is_transfer_station = len(self.graph.station_lines.get(name, [])) > 1

    def has_station(self, name):
        """Return True if a station with this exact name exists."""
        return name in self.station_to_number

    def station_number(self, name):
        """Return the station number for ``name``.

        Raises:
            KeyError: If the station does not exist.
        """
        if name not in self.station_to_number:
            raise KeyError(f"Unknown station: {name}")
        return self.station_to_number[name]

    def name_of(self, number):
        """Return the station name for a station number."""
        return self.number_to_station[number]

    def get_station(self, name):
        """Return the ``Station`` object for ``name``."""
        return self.stations[name]

    def lines_of(self, name):
        """Return the list of lines serving the station."""
        return list(self.graph.station_lines.get(name, []))

    def is_transfer_station(self, name):
        """Return True if the station is served by more than one line."""
        return len(self.lines_of(name)) > 1

    def station_names(self):
        """Return all station names, sorted."""
        return sorted(self.station_to_number)

    def line_names(self):
        """Return all line names, sorted."""
        return sorted(self.lines)

    def resolve_station_name(self, text):
        """Map user input to the official station name.

        Exact matches win; otherwise a lenient match ignoring case, spaces,
        hyphens and apostrophes is attempted. Returns None if no unique match.
        """
        text = str(text).strip()
        if text in self.station_to_number:
            return text
        key = _normalize_key(text)
        if not key:
            return None
        matches = [name for name in self.station_to_number if _normalize_key(name) == key]
        return matches[0] if len(matches) == 1 else None

    def resolve_line_name(self, text):
        """Map user input to the official line name, or None if unknown."""
        text = str(text).strip()
        if text in self.lines:
            return text
        key = _normalize_key(text)
        if not key:
            return None
        matches = [name for name in self.lines if _normalize_key(name) == key]
        return matches[0] if len(matches) == 1 else None
