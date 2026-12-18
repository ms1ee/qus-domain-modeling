"""
Subway network management.

``SubwayNetwork`` builds the weighted directed graph from the dataset, keeps
the mapping between official station names and station numbers, provides
station name standardisation, and supports data updates (adding lines,
modifying stations and distances).
"""

import difflib

try:
    from .data_loader import DATA_FILE_PATH, load_subway_data
    from .models import Edge, Graph
except ImportError:  # imported as a top-level module (src/ on sys.path)
    from data_loader import DATA_FILE_PATH, load_subway_data
    from models import Edge, Graph

_STATION_SUFFIX = "站"


def normalize_name(name):
    """Normalise a station name for lenient matching.

    Removes whitespace, lower-cases the text and strips a trailing "站"
    (station) suffix.
    """
    text = "".join(str(name).split()).lower()
    if len(text) > 1 and text.endswith(_STATION_SUFFIX):
        text = text[:-1]
    return text


class SubwayNetwork:
    """Subway network model built on top of ``Graph``.

    Attributes:
        graph: The underlying ``Graph`` (nodes are station numbers).
        station_to_number: Official station name -> station number.
        number_to_station: Station number -> official station name.
    """

    def __init__(self):
        self.graph = Graph()
        self.station_to_number = {}
        self.number_to_station = {}
        self._normalized_index = {}
        self._next_number = 1

    # ----- construction ----------------------------------------------------

    @classmethod
    def from_data(cls, data):
        """Create a network from an already loaded dataset dictionary."""
        network = cls()
        network.load_data(data)
        return network

    @classmethod
    def from_file(cls, path=DATA_FILE_PATH):
        """Create a network by loading the JSON dataset at ``path``."""
        return cls.from_data(load_subway_data(path))

    def load_data(self, data):
        """Populate the network from the dataset.

        Connections are added in their listed direction only.
        """
        for station in data.get("stations", []):
            self._ensure_station(station["name"], station.get("lines", []))
        for conn in data.get("connections", []):
            self.add_connection(conn["source"], conn["dest"], conn["distance"], conn["line"])

    # ----- internal helpers ------------------------------------------------

    def _ensure_station(self, name, lines=()):
        """Create the station if needed, merge in the given lines, return its number."""
        name = str(name).strip()
        if not name:
            raise ValueError("Station name must not be empty")
        if name not in self.station_to_number:
            number = f"S{self._next_number:04d}"
            self._next_number += 1
            self.station_to_number[name] = number
            self.number_to_station[number] = name
            self.graph.add_node(number)
            self.graph.set_station_lines(name, [])
            self._normalized_index[normalize_name(name)] = name
        merged = self.graph.get_station_lines(name)
        for line in lines:
            if line not in merged:
                merged.append(line)
        self.graph.set_station_lines(name, merged)
        return self.station_to_number[name]

    def _rebuild_index(self):
        """Rebuild the normalised name index from the official names."""
        self._normalized_index = {normalize_name(n): n for n in self.station_to_number}

    # ----- queries ---------------------------------------------------------

    def official_name(self, name):
        """Return the official station name matching ``name``, or None."""
        text = str(name).strip()
        if text in self.station_to_number:
            return text
        return self._normalized_index.get(normalize_name(text))

    def nearest_station(self, name):
        """Return the official name of the closest matching station, or None."""
        key = normalize_name(name)
        if not key:
            return None
        matches = difflib.get_close_matches(key, list(self._normalized_index.keys()), n=1, cutoff=0.5)
        if not matches:
            return None
        return self._normalized_index[matches[0]]

    def number_of(self, name):
        """Return the station number of an official station name, or None."""
        return self.station_to_number.get(name)

    def name_of(self, number):
        """Return the official station name of a station number, or None."""
        return self.number_to_station.get(number)

    def lines_of(self, name):
        """Return the lines serving a station (empty list if unknown)."""
        return self.graph.get_station_lines(name)

    def is_transfer_station(self, name):
        """Return True if the station is served by more than one line."""
        return len(self.lines_of(name)) > 1

    def all_station_names(self):
        """Return a sorted list of official station names."""
        return sorted(self.station_to_number.keys())

    def all_lines(self):
        """Return a sorted list of all line names in the network."""
        lines = set()
        for station_lines in self.graph.station_lines.values():
            lines.update(station_lines)
        return sorted(lines)

    def stations_on_line(self, line):
        """Return the official names of stations served by ``line``."""
        return [n for n in self.all_station_names() if line in self.lines_of(n)]

    @property
    def station_count(self):
        return len(self.station_to_number)

    @property
    def connection_count(self):
        return self.graph.num_edges

    # ----- updates ---------------------------------------------------------

    def add_connection(self, source, dest, distance, line, bidirectional=False):
        """Add a connection between two stations (creating them if needed).

        Args:
            source: Origin station name.
            dest: Destination station name.
            distance: Distance in meters.
            line: Line name.
            bidirectional: If True, also add the reverse direction.
        """
        src = self._ensure_station(source, [line])
        dst = self._ensure_station(dest, [line])
        self.graph.add_edge(Edge(src, dst, float(distance), line))
        if bidirectional:
            self.graph.add_edge(Edge(dst, src, float(distance), line))

    def add_line(self, line_name, station_names, distances, bidirectional=True):
        """Add a new line described by an ordered station sequence.

        Args:
            line_name: Name of the new line (must not already exist).
            station_names: Ordered list of at least two station names.
            distances: Distances (meters) between consecutive stations.
            bidirectional: Whether connections run in both directions.

        Raises:
            ValueError: On duplicate line, too few stations or mismatched distances.
        """
        if not line_name or not str(line_name).strip():
            raise ValueError("Line name must not be empty")
        if line_name in self.all_lines():
            raise ValueError(f"Line '{line_name}' already exists")
        if len(station_names) < 2:
            raise ValueError("A line needs at least two stations")
        if len(distances) != len(station_names) - 1:
            raise ValueError("Number of distances must equal number of stations minus one")
        for i in range(len(station_names) - 1):
            self.add_connection(
                station_names[i],
                station_names[i + 1],
                distances[i],
                line_name,
                bidirectional=bidirectional,
            )

    def update_station(self, name, new_name=None, lines=None):
        """Modify a station's name and/or lines.

        Args:
            name: Current station name (any accepted spelling).
            new_name: Optional new official name.
            lines: Optional replacement list of lines.

        Returns:
            str: The resulting official station name.

        Raises:
            KeyError: If the station does not exist.
            ValueError: If the new name is already used.
        """
        official = self.official_name(name)
        if official is None:
            raise KeyError(f"Station '{name}' does not exist")

        current_lines = list(lines) if lines is not None else self.lines_of(official)
        result = official

        if new_name and new_name.strip() and new_name.strip() != official:
            target = new_name.strip()
            if target in self.station_to_number:
                raise ValueError(f"Station '{target}' already exists")
            number = self.station_to_number.pop(official)
            self.station_to_number[target] = number
            self.number_to_station[number] = target
            self.graph.station_lines.pop(official, None)
            self._rebuild_index()
            result = target

        self.graph.set_station_lines(result, current_lines)
        return result

    def update_distance(self, source, dest, distance, line=None, bidirectional=True):
        """Update the distance of existing connection(s).

        Returns:
            int: Number of edges updated.

        Raises:
            KeyError: If the stations are unknown or no connection exists.
            ValueError: If the distance is negative.
        """
        if distance < 0:
            raise ValueError("Distance must be non-negative")
        src_name = self.official_name(source)
        dst_name = self.official_name(dest)
        if src_name is None or dst_name is None:
            raise KeyError("Unknown station in distance update")
        src = self.number_of(src_name)
        dst = self.number_of(dst_name)

        pairs = [(src, dst)]
        if bidirectional:
            pairs.append((dst, src))

        count = 0
        for a, b in pairs:
            for edge in self.graph.find_edges(a, b, line):
                edge.distance = float(distance)
                count += 1
        if count == 0:
            raise KeyError(f"No connection found between '{src_name}' and '{dst_name}'")
        return count
