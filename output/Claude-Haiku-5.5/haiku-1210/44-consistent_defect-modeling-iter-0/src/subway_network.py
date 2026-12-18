"""Subway network management: graph construction, station lookup and data updates."""

import copy
import difflib
import math

from data_loader import DATA_FILE_PATH, load_subway_data, save_subway_data
from models import Edge, Graph, Station

DEFAULT_NETWORK_NAME = "Beijing Subway"
DEFAULT_VERSION = "1.0"


class SubwayError(Exception):
    """Base class for subway network errors."""


class StationNotFoundError(SubwayError):
    """Raised when a station name cannot be resolved to any known station."""

    def __init__(self, name):
        self.name = name
        super().__init__(f"Station '{name}' does not exist")


def _clean(text):
    """Normalise whitespace in a name."""
    return " ".join(str(text or "").split())


def _compact(text):
    """Lower-case representation without whitespace, used for lenient matching."""
    return "".join(str(text or "").split()).lower()


def _parse_distance(value):
    """Return the distance as a finite float, or None when it is not numeric."""
    if isinstance(value, bool):
        return None
    try:
        result = float(value)
    except (TypeError, ValueError):
        return None
    if math.isnan(result) or math.isinf(result):
        return None
    return result


class SubwaySystem:
    """Holds the Beijing Subway network and provides lookup and update operations.

    Attributes:
        name: Network name.
        data_source: Path of the data file the network was loaded from.
        version: Data version string.
        stations: list of dicts {"name": str, "lines": [str]}.
        connections: list of dicts {"source", "dest", "distance", "line"}.
        station_to_number: dict station name -> station number.
        number_to_station: dict station number -> station name.
        graph: Graph built from the data (directed, as listed in the data).
        invalid_connections: connections skipped while building the graph.
    """

    def __init__(self, data=None, data_source=DATA_FILE_PATH):
        if data is None:
            data = load_subway_data(data_source)
        self.name = DEFAULT_NETWORK_NAME
        self.data_source = data_source
        self.version = DEFAULT_VERSION
        self.stations = []
        self.connections = []
        for st in data.get("stations", []):
            self.stations.append({
                "name": _clean(st.get("name")),
                "lines": [_clean(line) for line in st.get("lines", []) if _clean(line)],
            })
        for c in data.get("connections", []):
            self.connections.append({
                "source": _clean(c.get("source")),
                "dest": _clean(c.get("dest")),
                "distance": c.get("distance"),
                "line": _clean(c.get("line")),
            })
        self.station_to_number = {}
        self.number_to_station = {}
        self.graph = Graph()
        self.invalid_connections = []
        self._build()

    # ------------------------------------------------------------------ build
    def _build(self):
        """(Re)build station numbering and the graph from the raw station/connection data."""
        names = []
        lines_map = {}
        for st in self.stations:
            name = st["name"]
            if not name:
                continue
            if name not in lines_map:
                lines_map[name] = []
                names.append(name)
            for line in st["lines"]:
                if line not in lines_map[name]:
                    lines_map[name].append(line)
        for c in self.connections:
            for name in (c["source"], c["dest"]):
                if name and name not in lines_map:
                    lines_map[name] = []
                    names.append(name)

        # Station numbers are assigned by this system (caller), not by Graph.
        self.station_to_number = {name: index for index, name in enumerate(names)}
        self.number_to_station = {index: name for name, index in self.station_to_number.items()}

        self.graph = Graph()
        for name in names:
            number = self.station_to_number[name]
            self.graph.add_vertex(number)
            self.graph.set_station_lines(name, lines_map[name])

        self.invalid_connections = []
        for c in self.connections:
            distance = _parse_distance(c["distance"])
            if (distance is None or distance <= 0 or not c["source"] or not c["dest"]
                    or c["source"] == c["dest"] or not c["line"]):
                self.invalid_connections.append(c)
                continue
            self.graph.add_edge(Edge(
                self.station_to_number[c["source"]],
                self.station_to_number[c["dest"]],
                distance,
                c["line"],
            ))

    # ----------------------------------------------------------------- lookup
    def station_names(self):
        """Return the sorted list of all station names."""
        return sorted(self.station_to_number)

    def has_station(self, name):
        """Return True if an official station with this exact name exists."""
        return name in self.station_to_number

    def number_of(self, name):
        """Return the station number of an official station name."""
        if name not in self.station_to_number:
            raise StationNotFoundError(name)
        return self.station_to_number[name]

    def name_of(self, number):
        """Return the station name for a station number."""
        return self.number_to_station[number]

    def lines_of(self, name):
        """Return the lines serving a station (empty list if unknown)."""
        if name not in self.station_to_number:
            return []
        return self.graph.get_station_lines(name)

    def get_station(self, name):
        """Return a Station descriptor for an official station name."""
        number = self.number_of(name)
        return Station(name=name, station_id=str(number),
                       is_transfer_station=self.graph.is_transfer_station(name))

    def is_transfer_station(self, name):
        """Return True if the station is served by more than one line."""
        return self.graph.is_transfer_station(name)

    def all_lines(self):
        """Return the sorted list of all line names in the network."""
        lines = set()
        for st in self.stations:
            lines.update(st["lines"])
        for c in self.connections:
            if c["line"]:
                lines.add(c["line"])
        return sorted(lines)

    def resolve_station(self, text):
        """Standardise a user-entered station name.

        Resolution order: exact match, match ignoring case and spaces, substring
        match (shortest official name wins), then nearest name by string similarity.

        Returns:
            (official_name, matched) where matched is True when the input was not an exact name.

        Raises:
            StationNotFoundError: If no reasonable match exists.
        """
        query = _clean(text)
        if not query:
            raise StationNotFoundError(query)
        if query in self.station_to_number:
            return query, False
        names = self.station_names()
        compact = _compact(query)
        for name in names:
            if _compact(name) == compact:
                return name, False
        contains = [name for name in names if compact and compact in _compact(name)]
        if contains:
            return min(contains, key=lambda n: (len(n), n)), True
        close = difflib.get_close_matches(query, names, n=1, cutoff=0.4)
        if close:
            return close[0], True
        raise StationNotFoundError(query)

    # ---------------------------------------------------------------- updates
    def add_line(self, line_name, station_names, distances):
        """Add a new line through an ordered list of stations.

        Args:
            line_name: Name of the new line (must not already exist).
            station_names: Ordered station names served by the line.
            distances: Distances in meters between consecutive stations (len = stations - 1).
                The connections are created in both directions.
        """
        line_name = _clean(line_name)
        if not line_name:
            raise SubwayError("Line name cannot be empty")
        if line_name in self.all_lines():
            raise SubwayError(f"Line '{line_name}' already exists")
        stations = [_clean(n) for n in station_names]
        if len(stations) < 2:
            raise SubwayError("A line needs at least two stations")
        if len(distances) != len(stations) - 1:
            raise SubwayError("Number of distances must equal number of stations minus one")
        parsed = []
        for value in distances:
            distance = _parse_distance(value)
            if distance is None or distance <= 0:
                raise SubwayError(f"Invalid distance: {value}")
            parsed.append(distance)

        for name in stations:
            entry = next((st for st in self.stations if st["name"] == name), None)
            if entry is None:
                self.stations.append({"name": name, "lines": [line_name]})
            elif line_name not in entry["lines"]:
                entry["lines"].append(line_name)

        for index, distance in enumerate(parsed):
            a, b = stations[index], stations[index + 1]
            self.connections.append({"source": a, "dest": b, "distance": distance, "line": line_name})
            self.connections.append({"source": b, "dest": a, "distance": distance, "line": line_name})
        self._build()

    def modify_station(self, old_name, new_name=None, lines=None):
        """Rename a station and/or replace its line affiliations."""
        old = _clean(old_name)
        if old not in self.station_to_number:
            raise StationNotFoundError(old)
        target = _clean(new_name) if new_name else old
        if not target:
            raise SubwayError("New station name cannot be empty")
        if target != old and target in self.station_to_number:
            raise SubwayError(f"Station '{target}' already exists")

        found = False
        for st in self.stations:
            if st["name"] == old:
                st["name"] = target
                found = True
                if lines is not None:
                    st["lines"] = [_clean(line) for line in lines if _clean(line)]
        if not found:
            self.stations.append({
                "name": target,
                "lines": [_clean(line) for line in lines] if lines is not None else [],
            })
        for c in self.connections:
            if c["source"] == old:
                c["source"] = target
            if c["dest"] == old:
                c["dest"] = target
        self._build()

    def update_distance(self, station_a, station_b, distance):
        """Update the distance of all connections between two adjacent stations (both directions)."""
        a, b = _clean(station_a), _clean(station_b)
        value = _parse_distance(distance)
        if value is None or value <= 0:
            raise SubwayError(f"Invalid distance: {distance}")
        matched = 0
        for c in self.connections:
            if {c["source"], c["dest"]} == {a, b}:
                c["distance"] = value
                matched += 1
        if matched == 0:
            raise SubwayError(f"No connection exists between '{a}' and '{b}'")
        self._build()

    # ------------------------------------------------------------ persistence
    def to_data(self):
        """Return a deep copy of the network data in the data-file format."""
        return {
            "stations": copy.deepcopy(self.stations),
            "connections": copy.deepcopy(self.connections),
        }

    def save(self, path=DATA_FILE_PATH):
        """Persist the current network data to a JSON file."""
        save_subway_data(self.to_data(), path)
