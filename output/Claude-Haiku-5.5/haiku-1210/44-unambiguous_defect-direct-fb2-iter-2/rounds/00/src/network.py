"""Subway network management: station registry, connections and graph building.

The SubwayNetwork keeps the raw network data (stations, lines, connections)
and can rebuild the weighted undirected Graph after updates. Station numbers
are assigned here (by insertion order of stations), not by Graph.
"""

import copy

from data_loader import load_subway_data
from models import Edge, Graph


def normalize_name(raw):
    """Normalize a name: full-width spaces to spaces, collapse whitespace, strip."""
    if raw is None:
        return ""
    return " ".join(str(raw).replace("\u3000", " ").split())


def _lookup_key(name):
    """Loose key used for matching user-typed station names."""
    key = normalize_name(name).casefold().replace(" ", "")
    if key.endswith("站"):
        key = key[:-1]
    return key


def parse_distance(value):
    """Convert a raw distance value to a positive integer number of meters.

    Returns:
        int or None: The distance, or None if the value is not a valid positive number.
    """
    if value is None or isinstance(value, bool):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if number != number or number in (float("inf"), float("-inf")) or number <= 0:
        return None
    return int(round(number))


class SubwayNetwork:
    """Mutable model of the subway network backed by a weighted undirected graph.

    Attributes:
        graph: The Graph instance (vertices are station numbers).
        station_to_number: dict station name -> station number.
        number_to_name: dict station number -> station name.
        missing_station_refs: station names referenced by connections but absent
            from the station list (they are registered automatically).
        skipped_connections: human-readable descriptions of connections that
            could not be added to the graph (e.g. invalid distance).
    """

    def __init__(self, data):
        self._stations = {}        # name -> list[line]
        self._connections = []     # list of dicts: source, dest, distance, line
        self._key_index = {}       # lookup key -> name
        self.missing_station_refs = []
        self.skipped_connections = []
        self.graph = None
        self.station_to_number = {}
        self.number_to_name = {}
        self._load(data)
        self.rebuild()

    @classmethod
    def from_file(cls, path):
        """Create a network from a subway_data.json-style file."""
        return cls(load_subway_data(path))

    # ----- loading and building ------------------------------------------
    def _load(self, data):
        for station in data.get("stations", []):
            name = normalize_name(station.get("name"))
            if not name:
                continue
            lines = self._stations.setdefault(name, [])
            for line in station.get("lines", []) or []:
                line = normalize_name(line)
                if line and line not in lines:
                    lines.append(line)

        for conn in data.get("connections", []):
            source = normalize_name(conn.get("source"))
            dest = normalize_name(conn.get("dest"))
            line = normalize_name(conn.get("line"))
            for name in (source, dest):
                if name and name not in self._stations:
                    self._stations[name] = [line] if line else []
                    self.missing_station_refs.append(name)
            self._connections.append({
                "source": source,
                "dest": dest,
                "distance": conn.get("distance"),
                "line": line,
            })

    def rebuild(self):
        """Rebuild the graph, station numbering and lookup indexes from raw data."""
        graph = Graph()
        station_to_number = {}
        number_to_name = {}

        for number, (name, lines) in enumerate(self._stations.items()):
            station_to_number[name] = number
            number_to_name[number] = name
            graph.add_vertex(number)
            graph.set_station_lines(name, lines)

        self.skipped_connections = []
        for conn in self._connections:
            distance = parse_distance(conn["distance"])
            if distance is None:
                self.skipped_connections.append(
                    f"{conn['source']} -> {conn['dest']} ({conn['line']}): "
                    f"invalid distance {conn['distance']!r}"
                )
                continue
            if conn["source"] not in station_to_number or conn["dest"] not in station_to_number:
                self.skipped_connections.append(
                    f"{conn['source']} -> {conn['dest']} ({conn['line']}): unknown station"
                )
                continue
            graph.add_edge(Edge(
                station_to_number[conn["source"]],
                station_to_number[conn["dest"]],
                distance,
                conn["line"],
            ))

        self.graph = graph
        self.station_to_number = station_to_number
        self.number_to_name = number_to_name
        self._key_index = {_lookup_key(name): name for name in self._stations}

    # ----- queries --------------------------------------------------------
    def station_names(self):
        """Return all station names in their stored order."""
        return list(self._stations)

    def has_station(self, name):
        """Return True if the exact station name exists."""
        return normalize_name(name) in self._stations

    def standardize_station_name(self, raw):
        """Map user input to the official station name.

        Matching is tolerant of extra spaces, letter case and the optional
        trailing "站" character.

        Returns:
            str or None: The official name, or None if no station matches.
        """
        name = normalize_name(raw)
        if not name:
            return None
        if name in self._stations:
            return name
        return self._key_index.get(_lookup_key(name))

    def lines_of(self, name):
        """Return the list of lines serving a station (empty if unknown)."""
        return list(self._stations.get(normalize_name(name), []))

    def line_names(self):
        """Return a sorted list of all line names known to the network."""
        lines = set()
        for station_lines in self._stations.values():
            lines.update(station_lines)
        for conn in self._connections:
            if conn["line"]:
                lines.add(conn["line"])
        return sorted(lines)

    def transfer_stations(self):
        """Return names of stations served by more than one line."""
        return [name for name, lines in self._stations.items() if len(set(lines)) > 1]

    def connections(self):
        """Return a deep copy of the raw connection records."""
        return copy.deepcopy(self._connections)

    def raw_stations(self):
        """Return a deep copy of the station records (name -> lines)."""
        return copy.deepcopy(self._stations)

    # ----- data updates ---------------------------------------------------
    def add_line(self, line_name, station_names, distances):
        """Add a new line as an ordered sequence of stations.

        Args:
            line_name: Name of the new line (must not exist yet).
            station_names: Ordered station names along the line (at least 2).
                Unknown stations are created; known ones become interchanges.
            distances: Meters between consecutive stations (len = stations - 1).
        """
        line = normalize_name(line_name)
        if not line:
            raise ValueError("Line name must not be empty")
        if line in self.line_names():
            raise ValueError(f"Line '{line}' already exists")

        names = [normalize_name(n) for n in station_names]
        if len(names) < 2:
            raise ValueError("A line needs at least two stations")
        if any(not n for n in names):
            raise ValueError("Station names must not be empty")
        if len(set(names)) != len(names):
            raise ValueError("A line cannot contain duplicate stations")
        if len(distances) != len(names) - 1:
            raise ValueError("Expected one distance per pair of consecutive stations")
        parsed = []
        for value in distances:
            distance = parse_distance(value)
            if distance is None:
                raise ValueError(f"Invalid distance {value!r}")
            parsed.append(distance)

        for name in names:
            lines = self._stations.setdefault(name, [])
            if line not in lines:
                lines.append(line)

        for source, dest, distance in zip(names, names[1:], parsed):
            self._connections.append({
                "source": source, "dest": dest, "distance": distance, "line": line,
            })
        self.rebuild()

    def modify_station(self, name, new_name=None, lines=None):
        """Rename a station and/or replace its list of lines.

        Returns:
            str: The (possibly new) official name of the station.
        """
        old = normalize_name(name)
        if old not in self._stations:
            raise KeyError(f"Station '{old}' does not exist")

        target = old
        if new_name is not None:
            new = normalize_name(new_name)
            if not new:
                raise ValueError("New station name must not be empty")
            if new != old:
                if new in self._stations:
                    raise ValueError(f"Station '{new}' already exists")
                renamed = {}
                for key, value in self._stations.items():
                    renamed[new if key == old else key] = value
                self._stations = renamed
                for conn in self._connections:
                    if conn["source"] == old:
                        conn["source"] = new
                    if conn["dest"] == old:
                        conn["dest"] = new
                target = new

        if lines is not None:
            unique = []
            for line in lines:
                line = normalize_name(line)
                if line and line not in unique:
                    unique.append(line)
            self._stations[target] = unique

        self.rebuild()
        return target

    def update_distance(self, station_a, station_b, distance, line=None):
        """Update the distance of connection(s) between two adjacent stations.

        Args:
            station_a, station_b: Names of the two stations.
            distance: New distance in meters (positive).
            line: Optional line name to restrict the update to one line.

        Returns:
            int: Number of connection records updated.
        """
        value = parse_distance(distance)
        if value is None:
            raise ValueError(f"Invalid distance {distance!r}")
        a = normalize_name(station_a)
        b = normalize_name(station_b)
        line_filter = normalize_name(line) if line is not None else None

        count = 0
        for conn in self._connections:
            if {conn["source"], conn["dest"]} == {a, b}:
                if line_filter is None or conn["line"] == line_filter:
                    conn["distance"] = value
                    count += 1
        if count == 0:
            raise KeyError(f"No connection between '{a}' and '{b}'")
        self.rebuild()
        return count
