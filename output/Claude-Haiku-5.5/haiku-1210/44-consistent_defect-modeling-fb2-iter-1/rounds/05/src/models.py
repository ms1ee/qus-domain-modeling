"""
Graph data structures for the Beijing Subway network.

The network is a weighted directed graph: every Edge can only be traversed in
the direction in which it was declared. Stations are identified by station
numbers, which are assigned by the caller (see data_loader.build_graph).
"""


class Edge:
    """A directed connection between two stations.

    Attributes:
        source: station number of the origin station.
        dest: station number of the destination station.
        distance: distance in meters (also used as the edge weight).
        line: name of the subway line this connection belongs to.
    """

    __slots__ = ("source", "dest", "distance", "line")

    def __init__(self, source, dest, distance, line):
        self.source = source
        self.dest = dest
        self.distance = distance
        self.line = line

    @property
    def weight(self):
        """Edge weight used by path algorithms (the distance in meters)."""
        return self.distance

    def __repr__(self):
        return (f"Edge({self.source!r} -> {self.dest!r}, "
                f"{self.distance}m, line={self.line!r})")


class Graph:
    """Weighted directed graph of subway stations.

    Stations are stored under station numbers (used for adjacency lists) and
    are also addressable by their official names. Line affiliations are kept
    per station name in ``station_lines``.
    """

    def __init__(self):
        # station number -> list of outgoing Edge objects
        self._adj = {}
        self._edge_count = 0
        # station name -> list of line names serving the station
        self.station_lines = {}
        # station name <-> station number mappings
        self.station_to_number = {}
        self.number_to_station = {}

    # ------------------------------------------------------------------
    # Station management
    # ------------------------------------------------------------------
    def register_station(self, station_name, station_number):
        """Register a station with a caller-assigned station number."""
        existing_number = self.station_to_number.get(station_name)
        if existing_number is not None and existing_number != station_number:
            raise ValueError(f"Station '{station_name}' already registered "
                             f"with number {existing_number}")
        existing_name = self.number_to_station.get(station_number)
        if existing_name is not None and existing_name != station_name:
            raise ValueError(f"Station number {station_number} already used "
                             f"by '{existing_name}'")
        self.station_to_number[station_name] = station_number
        self.number_to_station[station_number] = station_name
        self.station_lines.setdefault(station_name, [])
        self._adj.setdefault(station_number, [])

    def has_station(self, station_name):
        """Return True if a station with this name is registered."""
        return station_name in self.station_to_number

    def number_of(self, station_name):
        """Return the station number for a station name, or None."""
        return self.station_to_number.get(station_name)

    def name_of(self, station_number):
        """Return the station name for a station number, or None."""
        return self.number_to_station.get(station_number)

    def station_names(self):
        """Return a list of all registered station names."""
        return list(self.station_to_number)

    def set_station_lines(self, station_name, lines):
        """Set the line affiliations of a station (duplicates removed)."""
        self.station_lines[station_name] = list(dict.fromkeys(lines))

    def lines_of(self, station_name):
        """Return the list of lines serving a station."""
        return list(self.station_lines.get(station_name, []))

    def add_line_to_station(self, station_name, line):
        """Add a line affiliation to a station if it is not already present."""
        lines = self.lines_of(station_name)
        if line not in lines:
            lines.append(line)
            self.set_station_lines(station_name, lines)

    def is_transfer_station(self, station_name):
        """A station is an interchange when it is served by more than one line."""
        return len(self.lines_of(station_name)) > 1

    def all_lines(self):
        """Return a sorted list of every line name present in the network."""
        lines = set()
        for station_lines in self.station_lines.values():
            lines.update(station_lines)
        return sorted(lines)

    def rename_station(self, old_name, new_name):
        """Rename a station; its station number and edges are preserved."""
        if old_name not in self.station_to_number:
            raise KeyError(f"Unknown station: {old_name!r}")
        if new_name in self.station_to_number:
            raise ValueError(f"Station name already exists: {new_name!r}")
        number = self.station_to_number.pop(old_name)
        self.station_to_number[new_name] = number
        self.number_to_station[number] = new_name
        self.station_lines[new_name] = self.station_lines.pop(old_name, [])

    # ------------------------------------------------------------------
    # Edge management
    # ------------------------------------------------------------------
    def add_edge(self, edge):
        """Add a directed edge. Both endpoints must already be registered."""
        if edge.source not in self._adj or edge.dest not in self._adj:
            raise KeyError(f"Edge references unregistered station: {edge!r}")
        self._adj[edge.source].append(edge)
        self._edge_count += 1

    def adjacent(self, station_number):
        """Return the outgoing edges of a station number."""
        return self._adj.get(station_number, [])

    def edges(self):
        """Iterate over every edge in the graph."""
        for edge_list in self._adj.values():
            for edge in edge_list:
                yield edge

    def find_edges(self, source, dest):
        """Return the list of edges going from ``source`` to ``dest``."""
        return [e for e in self._adj.get(source, []) if e.dest == dest]

    def update_distance(self, source, dest, distance):
        """Update the distance of every edge from source to dest.

        Returns the number of edges updated.
        """
        if distance <= 0:
            raise ValueError("Distance must be a positive number of meters")
        count = 0
        for edge in self._adj.get(source, []):
            if edge.dest == dest:
                edge.distance = distance
                count += 1
        return count

    # ------------------------------------------------------------------
    # Statistics
    # ------------------------------------------------------------------
    @property
    def node_count(self):
        """Number of stations (nodes) in the graph."""
        return len(self._adj)

    @property
    def edge_count(self):
        """Number of directed edges in the graph."""
        return self._edge_count
