"""Subway network model: station registry, graph construction and data updates.

Station numbers are assigned here (in order of first appearance) and used as
graph vertices. Station names are mapped to numbers via station_to_number.
Each listed connection is usable only in its listed direction.
"""

import difflib

from models import Edge, Graph

# Minimum similarity ratio (0..1) for an unknown name to be matched to a station.
NAME_MATCH_CUTOFF = 0.4


class StationNotFoundError(Exception):
    """Raised when a station name cannot be matched to any station."""


def normalize_station_name(name):
    """Return a comparison key for a station name.

    Removes whitespace and common separators, drops a trailing '站' and lowercases.
    """
    text = "".join(str(name).split()).lower()
    for token in ("站", "-", "_", "·"):
        text = text.replace(token, "")
    return text


class SubwayNetwork:
    """Subway network built from the subway_data.json content.

    Attributes:
        graph: The Graph instance (weighted directed graph of station numbers).
        station_to_number: Mapping station name -> station number.
        number_to_station: List mapping station number -> station name.
        connections: List of connection dicts as listed in the data (plus updates).
        line_stations: Mapping line name -> ordered list of station names.
        undeclared_stations: Station names used by connections but missing from
            the 'stations' list of the data.
        bidirectional: If True, a listed connection whose reverse is not listed is
            also traversable in the reverse direction. Defaults to False, so each
            connection is usable only in its listed direction.
    """

    def __init__(self, data, bidirectional=False):
        self.graph = Graph()
        self.station_to_number = {}
        self.number_to_station = []
        self.connections = []
        self.line_stations = {}
        self.undeclared_stations = []
        self.bidirectional = bidirectional
        self._load(data)

    # ------------------------------------------------------------------ build
    def _load(self, data):
        """Populate the network from the data dictionary."""
        stations = data.get("stations", [])
        connections = data.get("connections", [])

        declared = set()
        for station in stations:
            name = station["name"]
            declared.add(name)
            self._ensure_station(name)
            for line in station.get("lines", []):
                self._add_station_line(name, line)

        listed = set()
        for conn in connections:
            listed.add((conn["source"], conn["dest"], conn["line"]))

        for conn in connections:
            source = conn["source"]
            dest = conn["dest"]
            distance = int(conn["distance"])
            line = conn["line"]
            if source not in declared and source not in self.undeclared_stations:
                self.undeclared_stations.append(source)
            if dest not in declared and dest not in self.undeclared_stations:
                self.undeclared_stations.append(dest)
            add_reverse = self.bidirectional and (dest, source, line) not in listed
            self._add_segment(source, dest, distance, line, add_reverse)
            self.connections.append(
                {"source": source, "dest": dest, "distance": distance, "line": line}
            )

    def _ensure_station(self, name):
        """Return the number of a station, creating it if necessary."""
        if name in self.station_to_number:
            return self.station_to_number[name]
        number = len(self.number_to_station)
        self.number_to_station.append(name)
        self.station_to_number[name] = number
        self.graph.add_vertex(number)
        self.graph.set_station_lines(name, [])
        return number

    def _add_station_line(self, name, line):
        """Register a line as serving a station (no duplicates)."""
        lines = self.graph.station_lines.setdefault(name, [])
        if line not in lines:
            lines.append(line)

    def _record_line_order(self, line, source, dest):
        """Append stations to the ordered station list of a line."""
        names = self.line_stations.setdefault(line, [])
        for name in (source, dest):
            if name not in names:
                names.append(name)

    def _add_segment(self, source, dest, distance, line, add_reverse):
        """Add one connection (and optionally its reverse) to the graph."""
        src = self._ensure_station(source)
        dst = self._ensure_station(dest)
        self._add_station_line(source, line)
        self._add_station_line(dest, line)
        self._record_line_order(line, source, dest)
        self.graph.add_edge(Edge(src, dst, distance, line))
        if add_reverse and src != dst:
            self.graph.add_edge(Edge(dst, src, distance, line))

    # ---------------------------------------------------------------- queries
    def has_station(self, name):
        """Return True if the exact station name exists."""
        return name in self.station_to_number

    def station_names(self):
        """Return all station names sorted alphabetically."""
        return sorted(self.station_to_number)

    def number_of(self, name):
        """Return the station number of an exact station name.

        Raises:
            StationNotFoundError: If the name is unknown.
        """
        if name not in self.station_to_number:
            raise StationNotFoundError(name)
        return self.station_to_number[name]

    def name_of(self, number):
        """Return the station name for a station number."""
        return self.number_to_station[number]

    def lines_of(self, name):
        """Return a copy of the list of lines serving a station."""
        return list(self.graph.station_lines.get(name, []))

    def line_names(self):
        """Return all line names sorted alphabetically."""
        return sorted(self.line_stations)

    def stations_of_line(self, line):
        """Return the ordered station names of a line."""
        return list(self.line_stations.get(line, []))

    def resolve_station(self, query):
        """Standardize a user-supplied station name.

        Matching order: exact name, normalized name, then the nearest name by
        string similarity.

        Returns:
            tuple: (official station name, True if matched exactly/normalized,
                    False if matched to the nearest station).

        Raises:
            StationNotFoundError: If nothing sufficiently similar exists.
        """
        text = (query or "").strip()
        if not text:
            raise StationNotFoundError("empty station name")
        if text in self.station_to_number:
            return text, True
        normalized = normalize_station_name(text)
        norm_map = {}
        for name in self.station_names():
            norm_map.setdefault(normalize_station_name(name), name)
        if normalized in norm_map:
            return norm_map[normalized], True
        close = difflib.get_close_matches(
            normalized, list(norm_map), n=1, cutoff=NAME_MATCH_CUTOFF
        )
        if close:
            return norm_map[close[0]], False
        raise StationNotFoundError(text)

    # ---------------------------------------------------------------- updates
    def set_station_lines(self, name, lines):
        """Replace the list of lines serving an existing station.

        Raises:
            StationNotFoundError: If the station does not exist.
        """
        if name not in self.station_to_number:
            raise StationNotFoundError(name)
        self.graph.set_station_lines(name, lines)

    def add_line(self, line, station_names, distances):
        """Add a new line from an ordered station list and consecutive distances.

        Connections are added in the listed order (station i -> station i+1),
        unless the network was created with bidirectional=True.

        Args:
            line: New line name.
            station_names: Ordered station names along the line (at least 2).
            distances: Distances in meters between consecutive stations
                (len(station_names) - 1 values).

        Raises:
            ValueError: On duplicate line, bad counts, or invalid distances.
        """
        line = str(line).strip()
        if not line:
            raise ValueError("Line name must not be empty")
        if line in self.line_stations:
            raise ValueError(f"Line '{line}' already exists")
        if len(station_names) < 2:
            raise ValueError("A line needs at least two stations")
        if len(distances) != len(station_names) - 1:
            raise ValueError("Number of distances must be one less than number of stations")
        parsed = []
        for value in distances:
            distance = int(value)
            if distance <= 0:
                raise ValueError("Distances must be positive")
            parsed.append(distance)
        for index, distance in enumerate(parsed):
            source = station_names[index]
            dest = station_names[index + 1]
            self._add_segment(source, dest, distance, line, self.bidirectional)
            self.connections.append(
                {"source": source, "dest": dest, "distance": distance, "line": line}
            )

    def update_station(self, old_name, new_name=None, new_lines=None):
        """Rename a station and/or replace its lines.

        Returns:
            str: The (possibly new) station name.

        Raises:
            StationNotFoundError: If old_name does not exist.
            ValueError: If new_name already exists.
        """
        if old_name not in self.station_to_number:
            raise StationNotFoundError(old_name)
        current = old_name
        if new_name and new_name != old_name:
            if new_name in self.station_to_number:
                raise ValueError(f"Station '{new_name}' already exists")
            number = self.station_to_number.pop(old_name)
            self.station_to_number[new_name] = number
            self.number_to_station[number] = new_name
            self.graph.station_lines[new_name] = self.graph.station_lines.pop(old_name)
            for conn in self.connections:
                if conn["source"] == old_name:
                    conn["source"] = new_name
                if conn["dest"] == old_name:
                    conn["dest"] = new_name
            for names in self.line_stations.values():
                for index, name in enumerate(names):
                    if name == old_name:
                        names[index] = new_name
            current = new_name
        if new_lines is not None:
            self.graph.set_station_lines(current, new_lines)
        return current

    def update_distance(self, station_a, station_b, distance, line=None):
        """Update the distance between two adjacent stations.

        Updates the edge(s) in the listed direction(s) between the two stations.

        Args:
            station_a: First station name.
            station_b: Second station name.
            distance: New distance in meters (positive int).
            line: Optional line name to restrict the update to one line.

        Returns:
            int: Number of graph edges updated.

        Raises:
            StationNotFoundError: If a station does not exist.
            ValueError: If the distance is invalid or no connection exists.
        """
        distance = int(distance)
        if distance <= 0:
            raise ValueError("Distance must be positive")
        num_a = self.number_of(station_a)
        num_b = self.number_of(station_b)
        updated = self.graph.update_edge_distance(num_a, num_b, distance, line)
        if num_a != num_b:
            updated += self.graph.update_edge_distance(num_b, num_a, distance, line)
        for conn in self.connections:
            pair_matches = {conn["source"], conn["dest"]} == {station_a, station_b}
            if pair_matches and (line is None or conn["line"] == line):
                conn["distance"] = distance
        if updated == 0:
            raise ValueError(f"No connection between '{station_a}' and '{station_b}'")
        return updated

    def to_data(self):
        """Export the current network in the subway_data.json structure."""
        stations = [
            {"name": name, "lines": self.lines_of(name)} for name in self.number_to_station
        ]
        return {
            "stations": stations,
            "connections": [dict(conn) for conn in self.connections],
        }
