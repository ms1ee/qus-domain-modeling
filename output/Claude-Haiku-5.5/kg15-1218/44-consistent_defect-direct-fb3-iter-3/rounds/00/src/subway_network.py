"""Subway network model: station registry, graph construction and data updates.

``SubwayNetwork`` is the single entry point that the rest of the program uses
to access stations, lines and the underlying ``Graph``. It assigns station
numbers, resolves user-typed station names and supports data maintenance
operations (adding lines, modifying stations and updating distances).
"""

import difflib
import unicodedata

from data_loader import DATA_FILE_PATH, load_subway_data, save_subway_data
from models import Edge, Graph


class StationNotFoundError(LookupError):
    """Raised when a station name cannot be matched to any known station."""


class SubwayNetwork:
    """Subway network built from the dataset, with station name mapping.

    Attributes:
        station_to_number: dict mapping station name -> station number.
        number_to_station: dict mapping station number -> station name.
        graph: the weighted directed ``Graph``.
    """

    # Minimum difflib similarity used to match unknown names to the nearest station.
    MATCH_CUTOFF = 0.5

    def __init__(self, data=None):
        self.station_to_number = {}
        self.number_to_station = {}
        self.graph = Graph()
        self._next_number = 0
        self._normalized_index = {}  # normalized name -> official name
        if data is None:
            data = load_subway_data()
        self._build_from_data(data)

    # ------------------------------------------------------------------
    # Name handling
    # ------------------------------------------------------------------
    @staticmethod
    def normalize_name(name):
        """Return a canonical form of a station name used for matching.

        The name is NFKC-normalized, lower-cased, stripped of whitespace and
        of a trailing Chinese "station" suffix.
        """
        text = unicodedata.normalize("NFKC", str(name)).strip().lower()
        text = "".join(text.split())
        if text.endswith("站") and len(text) > 1:
            text = text[:-1]
        return text

    def resolve_station(self, query):
        """Map user input to an official station name.

        Resolution order: exact name, standardized name, then the nearest
        station name by string similarity.

        Returns:
            str: the official station name.

        Raises:
            StationNotFoundError: if nothing sufficiently similar exists.
        """
        text = "" if query is None else str(query).strip()
        if not text:
            raise StationNotFoundError("(empty)")
        if text in self.station_to_number:
            return text
        key = self.normalize_name(text)
        if key in self._normalized_index:
            return self._normalized_index[key]
        matches = difflib.get_close_matches(
            key, list(self._normalized_index.keys()), n=1, cutoff=self.MATCH_CUTOFF
        )
        if matches:
            return self._normalized_index[matches[0]]
        raise StationNotFoundError(text)

    # ------------------------------------------------------------------
    # Construction
    # ------------------------------------------------------------------
    def _build_from_data(self, data):
        """Populate stations and connections from the dataset dictionary."""
        for station in data.get("stations", []):
            self.add_station(station["name"], station.get("lines", []))
        for conn in data.get("connections", []):
            self.add_station(conn["source"])
            self.add_station(conn["dest"])
            # Connections are directed exactly as listed in the dataset.
            self.add_connection(
                conn["source"], conn["dest"], conn["distance"], conn["line"],
                bidirectional=False,
            )

    def add_station(self, name, lines=None):
        """Register a station (or merge lines into an existing one).

        Returns:
            int: the station number.
        """
        name = str(name).strip()
        if not name:
            raise ValueError("station name must not be empty")
        if name in self.station_to_number:
            number = self.station_to_number[name]
            if lines:
                current = self.graph.station_lines.get(name, [])
                for line in lines:
                    if line not in current:
                        current.append(line)
                self.graph.set_station_lines(name, current)
            return number

        number = self._next_number
        self._next_number += 1
        self.station_to_number[name] = number
        self.number_to_station[number] = name
        self.graph.add_vertex(number)
        self.graph.set_station_lines(name, lines or [])
        self._normalized_index[self.normalize_name(name)] = name
        return number

    def add_connection(self, source, dest, distance, line, bidirectional=False):
        """Add a connection between two existing stations.

        Args:
            source: name of the origin station.
            dest: name of the destination station.
            distance: distance in meters.
            line: line name.
            bidirectional: if True, also add the reverse direction.
        """
        src = self.get_station_number(source)
        dst = self.get_station_number(dest)
        if not isinstance(distance, (int, float)) or isinstance(distance, bool):
            raise ValueError("distance must be a number")
        self.graph.add_edge(Edge(src, dst, distance, line))
        if bidirectional:
            self.graph.add_edge(Edge(dst, src, distance, line))

    # ------------------------------------------------------------------
    # Queries
    # ------------------------------------------------------------------
    def get_station_number(self, name):
        """Return the number of an official station name."""
        if name not in self.station_to_number:
            raise StationNotFoundError(str(name))
        return self.station_to_number[name]

    def get_station_name(self, number):
        """Return the official name of a station number."""
        return self.number_to_station[number]

    def get_lines_of(self, name):
        """Return the list of lines serving a station."""
        return list(self.graph.station_lines.get(name, []))

    def all_lines(self):
        """Return a sorted list of every line name in the network."""
        lines = set()
        for station_lines in self.graph.station_lines.values():
            lines.update(station_lines)
        for edge in self.graph.edges():
            lines.add(edge.line)
        return sorted(lines)

    def stations_on_line(self, line):
        """Return the names of stations served by a line, in registry order."""
        return [
            name for name in self.station_to_number
            if line in self.graph.station_lines.get(name, [])
        ]

    # ------------------------------------------------------------------
    # Data maintenance
    # ------------------------------------------------------------------
    def add_line(self, line_name, station_names, distances, bidirectional=True):
        """Add a new line described by an ordered station list.

        Args:
            line_name: name of the new line (must not exist yet).
            station_names: ordered station names along the line.
            distances: distances (meters) between consecutive stations.
            bidirectional: whether trains run in both directions.
        """
        line_name = str(line_name).strip()
        if not line_name:
            raise ValueError("line name must not be empty")
        if line_name in self.all_lines():
            raise ValueError(f"line '{line_name}' already exists")
        if len(station_names) < 2:
            raise ValueError("a line needs at least two stations")
        if len(distances) != len(station_names) - 1:
            raise ValueError("need exactly one distance per consecutive station pair")

        for name in station_names:
            self.add_station(name, [line_name])
        for a, b, distance in zip(station_names, station_names[1:], distances):
            self.add_connection(a, b, distance, line_name, bidirectional=bidirectional)

    def update_distance(self, source, dest, distance, line=None, bidirectional=True):
        """Update the distance of existing connections.

        Returns:
            int: number of edges updated.
        """
        if distance < 0:
            raise ValueError("distance must be non-negative")
        src = self.get_station_number(source)
        dst = self.get_station_number(dest)
        pairs = [(src, dst)]
        if bidirectional and src != dst:
            pairs.append((dst, src))
        updated = 0
        for a, b in pairs:
            for edge in self.graph.get_edges(a, b):
                if line is None or edge.line == line:
                    edge.distance = distance
                    updated += 1
        return updated

    def modify_station(self, name, new_name=None, lines=None):
        """Change the lines and/or the official name of a station."""
        number = self.get_station_number(name)
        if lines is not None:
            self.graph.set_station_lines(name, lines)
        if new_name is None:
            return
        new_name = str(new_name).strip()
        if not new_name or new_name == name:
            return
        if new_name in self.station_to_number:
            raise ValueError(f"station '{new_name}' already exists")

        self.station_to_number.pop(name)
        self.station_to_number[new_name] = number
        self.number_to_station[number] = new_name
        self.graph.station_lines[new_name] = self.graph.station_lines.pop(name, [])
        self._normalized_index.pop(self.normalize_name(name), None)
        self._normalized_index[self.normalize_name(new_name)] = new_name

    def to_dict(self):
        """Export the current network in the dataset schema."""
        stations = [
            {"name": name, "lines": self.get_lines_of(name)}
            for name in self.station_to_number
        ]
        connections = []
        for edge in self.graph.edges():
            connections.append({
                "source": self.number_to_station[edge.source],
                "dest": self.number_to_station[edge.dest],
                "distance": edge.distance,
                "line": edge.line,
            })
        return {"stations": stations, "connections": connections}

    def save(self, path=DATA_FILE_PATH):
        """Persist the current network to a JSON file."""
        save_subway_data(self.to_dict(), path)
