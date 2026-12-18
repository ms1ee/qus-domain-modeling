"""Subway network modelling and data management.

SubwayNetwork owns the canonical station/connection data, assigns integer
station numbers, builds the weighted undirected Graph, and offers the data
update operations (add line, modify station, update distance).
"""

import re

from data_loader import DATA_FILE_PATH, load_subway_data, save_subway_data
from models import Edge, Graph


class NetworkError(Exception):
    """Raised for invalid network lookups or data updates."""


def _normalize_name(name):
    """Normalise a station name for lenient matching.

    Whitespace is removed, letters are lower-cased and a trailing '站'
    (station suffix) is dropped.
    """
    text = re.sub(r"\s+", "", name).lower()
    if text.endswith("站"):
        text = text[:-1]
    return text


def _is_valid_distance(value):
    """Return True if value is a positive real number of meters."""
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and value > 0
    )


class SubwayNetwork:
    """Subway network with station numbering, graph and data management.

    Attributes:
        station_to_number: dict station name -> station number.
        number_to_station: dict station number -> station name.
        graph: the Graph built from the current data.
        invalid_connections: list of messages describing skipped connections.
    """

    def __init__(self, data=None):
        if data is None:
            data = load_subway_data(DATA_FILE_PATH)
        self._stations = {}       # name -> ordered list of lines
        self._connections = []    # list of dicts with source/dest/distance/line
        self.station_to_number = {}
        self.number_to_station = {}
        self.graph = Graph()
        self.invalid_connections = []
        self._normalized = {}
        self._load(data)

    # ------------------------------------------------------------------
    # Construction
    # ------------------------------------------------------------------
    def _load(self, data):
        """Populate internal data from a dataset dict."""
        for station in data.get("stations", []):
            name = str(station.get("name", "")).strip()
            if not name:
                continue
            lines = [str(x).strip() for x in station.get("lines", []) if str(x).strip()]
            existing = self._stations.setdefault(name, [])
            for line in lines:
                if line not in existing:
                    existing.append(line)

        for conn in data.get("connections", []):
            self._connections.append({
                "source": str(conn.get("source", "")).strip(),
                "dest": str(conn.get("dest", "")).strip(),
                "distance": conn.get("distance"),
                "line": str(conn.get("line", "")).strip(),
            })
        self._rebuild()

    def _rebuild(self):
        """Reassign station numbers and rebuild the graph from raw data."""
        self.station_to_number = {}
        self.number_to_station = {}
        for number, name in enumerate(self._stations):
            self.station_to_number[name] = number
            self.number_to_station[number] = name

        self._normalized = {}
        for name in self._stations:
            self._normalized.setdefault(_normalize_name(name), name)

        self.graph = Graph()
        for name, lines in self._stations.items():
            number = self.station_to_number[name]
            self.graph.set_station_lines(name, lines)
            self.graph.add_vertex(number)

        self.invalid_connections = []
        for conn in self._connections:
            src, dst = conn["source"], conn["dest"]
            if src not in self.station_to_number or dst not in self.station_to_number:
                self.invalid_connections.append(
                    f"connection {src} -> {dst} ({conn['line']}) references an unknown station"
                )
                continue
            if src == dst:
                self.invalid_connections.append(
                    f"connection {src} -> {dst} ({conn['line']}) links a station to itself"
                )
                continue
            if not _is_valid_distance(conn["distance"]):
                self.invalid_connections.append(
                    f"connection {src} -> {dst} ({conn['line']}) has invalid distance {conn['distance']!r}"
                )
                continue
            self.graph.add_edge(Edge(
                self.station_to_number[src],
                self.station_to_number[dst],
                int(conn["distance"]),
                conn["line"],
            ))

    # ------------------------------------------------------------------
    # Lookup
    # ------------------------------------------------------------------
    @property
    def connections(self):
        """Return copies of the raw connection records."""
        return [dict(c) for c in self._connections]

    def station_names(self):
        """Return all station names sorted alphabetically."""
        return sorted(self._stations)

    def has_station(self, name):
        """Return True if the exact station name exists."""
        return name in self._stations

    def standardize_station_name(self, user_input):
        """Map user input to the official station name.

        Returns:
            the official station name, or None if no station matches.
        """
        if not isinstance(user_input, str):
            return None
        text = user_input.strip()
        if not text:
            return None
        if text in self._stations:
            return text
        return self._normalized.get(_normalize_name(text))

    def get_station_number(self, name):
        """Return the station number for an official station name."""
        try:
            return self.station_to_number[name]
        except KeyError as exc:
            raise NetworkError(f"unknown station: {name}") from exc

    def get_station_name(self, number):
        """Return the station name for a station number."""
        try:
            return self.number_to_station[number]
        except KeyError as exc:
            raise NetworkError(f"unknown station number: {number}") from exc

    def get_station_lines(self, name):
        """Return the list of lines serving a station (empty if unknown)."""
        return list(self._stations.get(name, []))

    def transfer_stations(self):
        """Return names of stations served by more than one line."""
        return sorted(name for name, lines in self._stations.items() if len(lines) > 1)

    def all_lines(self):
        """Return the sorted set of all line names in the network."""
        lines = set()
        for station_lines in self._stations.values():
            lines.update(station_lines)
        for conn in self._connections:
            if conn["line"]:
                lines.add(conn["line"])
        return sorted(lines)

    def line_stations(self, line):
        """Return the sorted names of stations served by a line."""
        return sorted(name for name, lines in self._stations.items() if line in lines)

    # ------------------------------------------------------------------
    # Data updates
    # ------------------------------------------------------------------
    def add_line(self, line_name, stations, distances):
        """Add a new line as an ordered sequence of stations.

        Args:
            line_name: name of the new line; must not already exist.
            stations: ordered list of station names (at least two).
            distances: list of meter distances between consecutive stations.

        Raises:
            NetworkError: if the input is invalid.
        """
        line_name = (line_name or "").strip()
        if not line_name:
            raise NetworkError("line name cannot be empty")
        if line_name in self.all_lines():
            raise NetworkError(f"line already exists: {line_name}")
        names = [str(s).strip() for s in stations]
        if len(names) < 2:
            raise NetworkError("a line needs at least two stations")
        if any(not n for n in names):
            raise NetworkError("station names cannot be empty")
        if len(set(names)) != len(names):
            raise NetworkError("a line cannot contain duplicate stations")
        if len(distances) != len(names) - 1:
            raise NetworkError("exactly one distance is required between consecutive stations")
        for distance in distances:
            if not _is_valid_distance(distance):
                raise NetworkError(f"invalid distance: {distance!r}")

        for name in names:
            if name in self._stations:
                if line_name not in self._stations[name]:
                    self._stations[name].append(line_name)
            else:
                self._stations[name] = [line_name]
        for i in range(len(names) - 1):
            self._connections.append({
                "source": names[i],
                "dest": names[i + 1],
                "distance": int(distances[i]),
                "line": line_name,
            })
        self._rebuild()

    def update_station(self, name, new_name=None, lines=None):
        """Modify a station's name and/or its line list.

        Args:
            name: current (official or lenient) station name.
            new_name: optional new official name.
            lines: optional replacement list of line names.

        Raises:
            NetworkError: if the station does not exist or the update is invalid.
        """
        official = self.standardize_station_name(name)
        if official is None:
            raise NetworkError(f"unknown station: {name}")

        if lines is not None:
            cleaned = [str(x).strip() for x in lines if str(x).strip()]
            if not cleaned:
                raise NetworkError("a station must belong to at least one line")
            self._stations[official] = list(dict.fromkeys(cleaned))

        target = (new_name or "").strip()
        if target and target != official:
            if target in self._stations:
                raise NetworkError(f"station already exists: {target}")
            self._stations = {
                (target if key == official else key): value
                for key, value in self._stations.items()
            }
            for conn in self._connections:
                if conn["source"] == official:
                    conn["source"] = target
                if conn["dest"] == official:
                    conn["dest"] = target
        self._rebuild()

    def update_distance(self, station_a, station_b, distance, line=None):
        """Update the distance of the connection(s) between two stations.

        Args:
            station_a, station_b: station names.
            distance: new distance in meters (positive number).
            line: optional line name to restrict the update to one connection.

        Raises:
            NetworkError: if no matching connection exists or input is invalid.
        """
        a = self.standardize_station_name(station_a)
        b = self.standardize_station_name(station_b)
        if a is None or b is None:
            raise NetworkError("unknown station in distance update")
        if a == b:
            raise NetworkError("a connection needs two different stations")
        if not _is_valid_distance(distance):
            raise NetworkError(f"invalid distance: {distance!r}")

        matches = [
            c for c in self._connections
            if {c["source"], c["dest"]} == {a, b} and (line is None or c["line"] == line)
        ]
        if not matches:
            raise NetworkError(f"no connection between {a} and {b}")
        for conn in matches:
            conn["distance"] = int(distance)
        self._rebuild()

    def to_dict(self):
        """Export the current network as a dataset dict (same format as the file)."""
        return {
            "stations": [
                {"name": name, "lines": list(lines)}
                for name, lines in self._stations.items()
            ],
            "connections": [dict(c) for c in self._connections],
        }

    def save(self, path=DATA_FILE_PATH):
        """Persist the current network to a JSON file."""
        save_subway_data(self.to_dict(), path)
