"""Subway network construction and management.

``SubwayNetwork`` owns the mapping between station names and station numbers,
the ``Graph`` instance, and a per-line index of stations. ``build_network``
creates a network from the parsed subway_data.json content.
"""

from .models import Edge, Graph


class SubwayNetwork:
    """Container for the subway graph and its name/number/line indexes.

    Attributes:
        graph: The ``Graph`` instance (station numbers are vertices).
        station_to_number: dict mapping station name -> station number.
        number_to_name: dict mapping station number -> station name.
        line_stations: dict mapping line name -> list of station names.
    """

    def __init__(self):
        self.graph = Graph()
        self.station_to_number = {}
        self.number_to_name = {}
        self.line_stations = {}
        self._next_number = 0

    # ----- stations --------------------------------------------------------
    def has_station(self, name):
        """Return True if a station with this name exists."""
        return name in self.station_to_number

    def add_station(self, name, lines=()):
        """Add a station (or merge lines into an existing station).

        Args:
            name: Official station name.
            lines: Iterable of line names serving the station.

        Returns:
            int: The station number.
        """
        if not isinstance(name, str) or not name.strip():
            raise ValueError("station name must be a non-empty string")
        name = name.strip()
        new_lines = [line for line in lines if line]

        if name in self.station_to_number:
            number = self.station_to_number[name]
            merged = self.graph.get_station_lines(name)
            for line in new_lines:
                if line not in merged:
                    merged.append(line)
            self.graph.set_station_lines(name, merged)
        else:
            number = self._next_number
            self._next_number += 1
            self.station_to_number[name] = number
            self.number_to_name[number] = name
            self.graph.add_node(number)
            self.graph.set_station_lines(name, new_lines)

        for line in new_lines:
            self._index(line, name)
        return number

    def get_number(self, name):
        """Return the station number for ``name`` (KeyError if unknown)."""
        return self.station_to_number[name]

    def get_name(self, number):
        """Return the station name for ``number`` (KeyError if unknown)."""
        return self.number_to_name[number]

    def station_names(self):
        """Return all station names sorted alphabetically."""
        return sorted(self.station_to_number)

    @property
    def num_stations(self):
        """Number of stations in the network."""
        return len(self.station_to_number)

    def lines_of(self, name):
        """Return the list of lines serving a station."""
        return self.graph.get_station_lines(name)

    def set_station_lines(self, name, lines):
        """Replace the lines serving an existing station."""
        if name not in self.station_to_number:
            raise KeyError(name)
        self.graph.set_station_lines(name, [line for line in lines if line])
        self._rebuild_line_index()

    def rename_station(self, old_name, new_name):
        """Rename an existing station, keeping its number and connections."""
        if old_name not in self.station_to_number:
            raise KeyError(old_name)
        new_name = new_name.strip()
        if not new_name:
            raise ValueError("new station name must be non-empty")
        if new_name == old_name:
            return
        if new_name in self.station_to_number:
            raise ValueError(f"station '{new_name}' already exists")
        number = self.station_to_number.pop(old_name)
        self.station_to_number[new_name] = number
        self.number_to_name[number] = new_name
        self.graph.station_lines[new_name] = self.graph.station_lines.pop(old_name, [])
        self._rebuild_line_index()

    # ----- lines -----------------------------------------------------------
    def lines(self):
        """Return a sorted list of all line names in the network."""
        return sorted(self.line_stations)

    def stations_on_line(self, line):
        """Return the station names served by ``line``."""
        return list(self.line_stations.get(line, []))

    # ----- connections -----------------------------------------------------
    def add_connection(self, source_name, dest_name, distance, line):
        """Add an undirected connection between two stations on a line.

        Missing stations are created automatically.

        Args:
            source_name: Name of the first station.
            dest_name: Name of the second station.
            distance: Distance in meters (positive number).
            line: Line name.

        Returns:
            Edge: The forward ``Edge`` stored in the graph.
        """
        if source_name == dest_name:
            raise ValueError("a connection must join two different stations")
        if not isinstance(distance, (int, float)) or isinstance(distance, bool) or distance <= 0:
            raise ValueError("distance must be a positive number of meters")
        if not line:
            raise ValueError("line name must be non-empty")
        src = self.add_station(source_name, [line])
        dst = self.add_station(dest_name, [line])
        edge = Edge(src, dst, distance, line)
        self.graph.add_edge(edge)
        return edge

    def connecting_edges(self, name_a, name_b, line=None):
        """Return all directed edges between two stations (both directions).

        Args:
            name_a: First station name.
            name_b: Second station name.
            line: Optional line filter.

        Returns:
            list[Edge]: Edges a->b and b->a matching the filter.
        """
        a = self.get_number(name_a)
        b = self.get_number(name_b)
        result = []
        for edge in self.graph.adj(a):
            if edge.dest == b and (line is None or edge.line == line):
                result.append(edge)
        for edge in self.graph.adj(b):
            if edge.dest == a and (line is None or edge.line == line):
                result.append(edge)
        return result

    # ----- internal helpers ------------------------------------------------
    def _index(self, line, name):
        stations = self.line_stations.setdefault(line, [])
        if name not in stations:
            stations.append(name)

    def _rebuild_line_index(self):
        self.line_stations = {}
        for name in self.number_to_name.values():
            for line in self.graph.get_station_lines(name):
                self._index(line, name)


def build_network(data):
    """Build a ``SubwayNetwork`` from the parsed subway_data.json content.

    Duplicate connections (same station pair and line, in either direction)
    are ignored; the first occurrence is kept. Self-loops are skipped.

    Args:
        data: dict with ``stations`` and ``connections`` lists.

    Returns:
        SubwayNetwork: The constructed network.
    """
    network = SubwayNetwork()
    for station in data.get("stations", []):
        network.add_station(station["name"], station.get("lines", []))

    seen = set()
    for conn in data.get("connections", []):
        src = conn["source"]
        dst = conn["dest"]
        line = conn["line"]
        if src == dst:
            continue
        key = (frozenset((src, dst)), line)
        if key in seen:
            continue
        seen.add(key)
        network.add_connection(src, dst, conn["distance"], line)
    return network
