"""Subway network modelling: station/line/connection management and graph construction.

The network keeps the editable raw data (declared stations with their lines,
and the list of connections) and rebuilds the weighted Graph whenever the data
is changed. Station numbers are assigned here (the caller of Graph), in sorted
order of station names.
"""

import json

from data_loader import DATA_FILE_PATH, load_subway_data
from models import Edge, Graph


def _validate_distance(distance):
    """Ensure a distance is a positive integer number of meters."""
    if isinstance(distance, bool) or not isinstance(distance, int) or distance <= 0:
        raise ValueError("distance must be a positive integer number of meters")


class SubwayNetwork:
    """Editable model of the Beijing Subway network backed by a weighted graph.

    Attributes:
        graph: The Graph built from the current data.
        station_to_number: dict mapping station name -> station number.
        number_to_name: dict mapping station number -> station name.
    """

    def __init__(self, data):
        self._declared_stations = {}   # name -> list of lines (from the stations list)
        self._connections = []         # list of dicts: source, dest, distance, line
        self.graph = None
        self.station_to_number = {}
        self.number_to_name = {}
        self._fold_index = {}
        self._load(data)
        self.rebuild()

    @classmethod
    def from_file(cls, path=DATA_FILE_PATH):
        """Create a network from a subway_data.json file."""
        return cls(load_subway_data(path))

    # ------------------------------------------------------------------
    # Loading and graph construction
    # ------------------------------------------------------------------
    def _load(self, data):
        """Populate the raw data structures from the dataset dictionary."""
        for station in data.get("stations", []):
            name = str(station["name"]).strip()
            lines = [str(line).strip() for line in station.get("lines", [])]
            bucket = self._declared_stations.setdefault(name, [])
            for line in lines:
                if line not in bucket:
                    bucket.append(line)
        for conn in data.get("connections", []):
            self._connections.append(
                self._make_connection(conn["source"], conn["dest"], conn["distance"], conn["line"])
            )

    @staticmethod
    def _make_connection(source, dest, distance, line):
        """Create a normalized connection record."""
        return {
            "source": str(source).strip(),
            "dest": str(dest).strip(),
            "distance": distance,
            "line": str(line).strip(),
        }

    def rebuild(self):
        """Rebuild the weighted graph and the station number mappings from the raw data."""
        station_lines = {name: list(lines) for name, lines in self._declared_stations.items()}
        for conn in self._connections:
            for end in (conn["source"], conn["dest"]):
                bucket = station_lines.setdefault(end, [])
                if conn["line"] not in bucket:
                    bucket.append(conn["line"])

        names = sorted(station_lines)
        self.station_to_number = {name: idx for idx, name in enumerate(names)}
        self.number_to_name = {idx: name for name, idx in self.station_to_number.items()}
        self._fold_index = {name.casefold(): name for name in names}

        graph = Graph()
        for name in names:
            graph.set_station_lines(name, station_lines[name])
            graph.add_node(self.station_to_number[name])
        for conn in self._connections:
            graph.add_edge(Edge(
                self.station_to_number[conn["source"]],
                self.station_to_number[conn["dest"]],
                conn["distance"],
                conn["line"],
            ))
        self.graph = graph

    # ------------------------------------------------------------------
    # Read access and name resolution
    # ------------------------------------------------------------------
    @property
    def declared_stations(self):
        """Copy of the declared station mapping: name -> list of lines."""
        return {name: list(lines) for name, lines in self._declared_stations.items()}

    @property
    def connections(self):
        """Copy of the list of connection records."""
        return [dict(conn) for conn in self._connections]

    def station_names(self):
        """Sorted list of all station names in the network."""
        return sorted(self.station_to_number)

    def line_names(self):
        """Sorted list of all line names in the network."""
        lines = set()
        for station_lines in self.graph.station_lines.values():
            lines.update(station_lines)
        return sorted(lines)

    def lines_of(self, station_name):
        """Return the list of lines serving a station (empty if unknown)."""
        return list(self.graph.station_lines.get(station_name, []))

    def stations_on_line(self, line_name):
        """Return the sorted list of stations served by a line."""
        return sorted(name for name, lines in self.graph.station_lines.items() if line_name in lines)

    def transfer_stations(self):
        """Return the sorted list of stations served by more than one line."""
        return sorted(name for name, lines in self.graph.station_lines.items() if len(lines) > 1)

    def resolve_station(self, name):
        """Return the official station name matching the input, or None.

        Matching is exact after trimming whitespace, falling back to a
        case-insensitive comparison.
        """
        if not isinstance(name, str):
            return None
        text = name.strip()
        if text in self.station_to_number:
            return text
        return self._fold_index.get(text.casefold())

    def resolve_line(self, name):
        """Return the official line name matching the input, or None (case-insensitive)."""
        if not isinstance(name, str):
            return None
        text = name.strip()
        lines = self.line_names()
        if text in lines:
            return text
        for line in lines:
            if line.casefold() == text.casefold():
                return line
        return None

    # ------------------------------------------------------------------
    # Data update operations
    # ------------------------------------------------------------------
    def add_line(self, line_name, stations, distances):
        """Add a new line as a sequence of stations joined by connections.

        Args:
            line_name: Name of the new line (must not already exist).
            stations: Ordered list of station names (at least two, all distinct).
            distances: List of positive integer distances (meters), one per consecutive pair.

        Raises:
            ValueError: If the input is inconsistent.
        """
        name = str(line_name).strip()
        if not name:
            raise ValueError("line name must not be empty")
        if self.resolve_line(name) is not None:
            raise ValueError("line '%s' already exists" % name)

        stations = [str(s).strip() for s in stations]
        if len(stations) < 2:
            raise ValueError("a line needs at least two stations")
        if len(set(stations)) != len(stations):
            raise ValueError("a line cannot visit the same station twice")
        if len(distances) != len(stations) - 1:
            raise ValueError("expected %d distances, got %d" % (len(stations) - 1, len(distances)))
        for distance in distances:
            _validate_distance(distance)

        for station in stations:
            bucket = self._declared_stations.setdefault(station, [])
            if name not in bucket:
                bucket.append(name)

        for idx, distance in enumerate(distances):
            self._connections.append(
                self._make_connection(stations[idx], stations[idx + 1], distance, name)
            )
        self.rebuild()

    def modify_station(self, name, new_name=None, lines=None):
        """Rename a station and/or replace its declared line list.

        Args:
            name: Current official station name.
            new_name: Optional new name.
            lines: Optional new list of line names.

        Raises:
            KeyError: If the station does not exist.
            ValueError: If the new name is already used by another station.
        """
        current = self.resolve_station(name)
        if current is None:
            raise KeyError("station '%s' does not exist" % name)

        target = str(new_name).strip() if new_name else current
        if target != current and self.resolve_station(target) is not None:
            raise ValueError("station '%s' already exists" % target)

        base = self._declared_stations.pop(current, self.lines_of(current))
        if lines is not None:
            new_lines = []
            for line in lines:
                cleaned = str(line).strip()
                if cleaned and cleaned not in new_lines:
                    new_lines.append(cleaned)
        else:
            new_lines = list(base)
        self._declared_stations[target] = new_lines

        if target != current:
            for conn in self._connections:
                if conn["source"] == current:
                    conn["source"] = target
                if conn["dest"] == current:
                    conn["dest"] = target
        self.rebuild()

    def update_distance(self, source, dest, distance, line=None):
        """Update the distance of the connection(s) between two adjacent stations.

        Args:
            source: One station name of the connection.
            dest: The other station name of the connection.
            distance: New positive integer distance in meters.
            line: Optional line name to restrict the update to one line.

        Returns:
            int: Number of connection records updated.

        Raises:
            KeyError: If a station or matching connection does not exist.
            ValueError: If the distance is invalid.
        """
        _validate_distance(distance)
        s = self.resolve_station(source)
        d = self.resolve_station(dest)
        if s is None or d is None:
            raise KeyError("unknown station in connection %r - %r" % (source, dest))
        target_line = None
        if line is not None:
            target_line = self.resolve_line(line)
            if target_line is None:
                raise KeyError("unknown line '%s'" % line)

        count = 0
        for conn in self._connections:
            pair_match = (conn["source"] == s and conn["dest"] == d) or (conn["source"] == d and conn["dest"] == s)
            if pair_match and (target_line is None or conn["line"] == target_line):
                conn["distance"] = distance
                count += 1
        if count == 0:
            raise KeyError("no connection between '%s' and '%s'" % (source, dest))
        self.rebuild()
        return count

    # ------------------------------------------------------------------
    # Persistence
    # ------------------------------------------------------------------
    def to_dict(self):
        """Return the current data in the subway_data.json structure."""
        stations = [{"name": name, "lines": list(lines)}
                    for name, lines in sorted(self._declared_stations.items())]
        return {"stations": stations, "connections": self.connections}

    def save(self, path=DATA_FILE_PATH):
        """Write the current data to a JSON file."""
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(self.to_dict(), handle, ensure_ascii=False, indent=2)
