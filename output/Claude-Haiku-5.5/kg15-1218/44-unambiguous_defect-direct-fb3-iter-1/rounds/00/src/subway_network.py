"""Subway network model built from the JSON data set.

``SubwayNetwork`` keeps the editable station and connection data, maintains
the station-name to station-number mapping and builds the ``Graph`` used by
the path search. Data update operations (add a line, change a distance,
rename a station, ...) modify the data and rebuild the graph.
"""

import difflib
import re

from data_loader import DataError, load_subway_data, save_subway_data
from models import Edge, Graph


# Keywords that identify the named lines regardless of their spelling.
_LINE_KEYWORDS = (
    ("changping", "changping"),
    ("昌平", "changping"),
    ("yizhuang", "yizhuang"),
    ("亦庄", "yizhuang"),
    ("fangshan", "fangshan"),
    ("房山", "fangshan"),
    ("airport", "airport"),
    ("机场", "airport"),
)


def normalize_line_name(name):
    """Return a canonical key for a line name.

    "Line 1", "1号线" and "1" all map to ``line-1``; "Changping Line" and
    "昌平线" both map to ``changping``.
    """
    if not name:
        return ""
    text = str(name).strip().lower()
    for keyword, canonical in _LINE_KEYWORDS:
        if keyword in text:
            return canonical
    match = re.search(r"(\d+)", text)
    if match:
        return "line-" + str(int(match.group(1)))
    return re.sub(r"\s+", "", text)


def normalize_text(text):
    """Collapse internal whitespace and strip leading/trailing spaces."""
    return re.sub(r"\s+", " ", str(text)).strip()


def _lookup_key(name):
    """Key used for case- and space-insensitive station matching."""
    return re.sub(r"\s+", "", str(name)).casefold()


def _base_key(name):
    """Lookup key with an optional trailing '站' (station) suffix removed."""
    key = _lookup_key(name)
    return key[:-1] if key.endswith("站") else key


def _positive_int(value):
    """Convert a distance value to a positive integer number of meters."""
    try:
        number = int(float(value))
    except (TypeError, ValueError) as exc:
        raise ValueError("distance must be a positive integer number of meters") from exc
    if number <= 0:
        raise ValueError("distance must be a positive integer number of meters")
    return number


def _line_sort_key(line):
    """Sort lines numerically where possible, otherwise alphabetically."""
    match = re.search(r"(\d+)", line)
    if match:
        return (0, int(match.group(1)), line)
    return (1, 0, line)


class SubwayNetwork:
    """Editable model of the Beijing Subway network.

    Station numbers are assigned in the order stations appear in the data set
    (0, 1, 2, ...) and are rebuilt whenever the data changes.
    """

    def __init__(self, data=None):
        if data is None:
            data = load_subway_data()
        self._stations = {}      # station name -> list[str] of lines
        self._connections = []   # list of connection dictionaries
        self.station_to_number = {}
        self.number_to_station = {}
        self.graph = Graph()
        self._load(data)
        self.rebuild()

    # ----- construction ------------------------------------------------------
    def _load(self, data):
        """Populate internal data structures from the raw data dictionary."""
        for item in data["stations"]:
            name = normalize_text(item["name"])
            if not name:
                raise DataError("station name cannot be empty")
            self._add_station(name, item.get("lines", []))
        for item in data["connections"]:
            self._connections.append(
                self._make_connection(item["source"], item["dest"], item["distance"], item["line"])
            )

    @staticmethod
    def _make_connection(source, dest, distance, line):
        """Create a normalized connection dictionary."""
        try:
            dist = int(distance)
        except (TypeError, ValueError) as exc:
            raise DataError(
                f"invalid distance {distance!r} for connection {source} - {dest}"
            ) from exc
        return {
            "source": normalize_text(source),
            "dest": normalize_text(dest),
            "distance": dist,
            "line": normalize_text(line),
        }

    def _add_station(self, name, lines):
        """Register a station (or merge lines into an existing one)."""
        existing = self._stations.setdefault(name, [])
        for line in lines:
            line = normalize_text(line)
            if line and line not in existing:
                existing.append(line)

    def rebuild(self):
        """Recreate station numbers and the graph from the current data.

        Connections referring to unknown stations, or with non-positive
        distances, are skipped here; ``DataIntegrityChecker`` reports them.
        """
        self.station_to_number = {}
        self.number_to_station = {}
        graph = Graph()
        for index, name in enumerate(self._stations):
            self.station_to_number[name] = index
            self.number_to_station[index] = name
            graph.add_vertex(index)
            graph.set_station_lines(name, self._stations[name])
        for conn in self._connections:
            source = self.station_to_number.get(conn["source"])
            dest = self.station_to_number.get(conn["dest"])
            if source is None or dest is None or source == dest or conn["distance"] <= 0:
                continue
            graph.add_edge(Edge(source, dest, conn["distance"], conn["line"]))
        self.graph = graph

    # ----- queries -----------------------------------------------------------
    def station_names(self):
        """Return all station names in data order."""
        return list(self._stations.keys())

    def lines_of_station(self, name):
        """Return the lines serving a station (empty list if unknown)."""
        return list(self._stations.get(name, []))

    def is_transfer_station(self, name):
        """Return True if the station is served by more than one line."""
        return len(self._stations.get(name, [])) > 1

    def resolve_station(self, name):
        """Map user input to an official station name, or None if unknown.

        Matching ignores case, spaces and a trailing '站' suffix.
        """
        if name is None:
            return None
        text = normalize_text(name)
        if not text:
            return None
        if text in self._stations:
            return text
        target = _base_key(text)
        for station in self._stations:
            if _base_key(station) == target:
                return station
        return None

    def suggest_stations(self, name, limit=3):
        """Return up to ``limit`` station names similar to ``name``."""
        return difflib.get_close_matches(
            normalize_text(name), self.station_names(), n=limit, cutoff=0.4
        )

    def lines(self):
        """Return all line names in the network, sorted naturally."""
        found = set()
        for station_lines in self._stations.values():
            found.update(station_lines)
        for conn in self._connections:
            found.add(conn["line"])
        return sorted(found, key=_line_sort_key)

    def resolve_line(self, name):
        """Map user input to the canonical line name, or None if unknown."""
        key = normalize_line_name(name)
        if not key:
            return None
        for line in self.lines():
            if normalize_line_name(line) == key:
                return line
        return None

    def stations_on_line(self, line):
        """Return the stations served by ``line`` in data order."""
        key = normalize_line_name(line)
        return [
            station
            for station, station_lines in self._stations.items()
            if any(normalize_line_name(item) == key for item in station_lines)
        ]

    def connections(self):
        """Return a copy of all connection dictionaries."""
        return [dict(conn) for conn in self._connections]

    def _find_connections(self, a, b, line=None):
        """Return the connection dictionaries joining stations a and b."""
        line_key = normalize_line_name(line) if line else None
        matches = []
        for conn in self._connections:
            pair_ok = (conn["source"] == a and conn["dest"] == b) or (
                conn["source"] == b and conn["dest"] == a
            )
            if not pair_ok:
                continue
            if line_key is not None and normalize_line_name(conn["line"]) != line_key:
                continue
            matches.append(conn)
        return matches

    # ----- data updates ------------------------------------------------------
    def _require_station(self, name):
        """Return the canonical station name or raise ValueError."""
        canonical = self.resolve_station(name)
        if canonical is None:
            raise ValueError(f"station '{name}' does not exist")
        return canonical

    def update_distance(self, a, b, distance, line=None):
        """Change the distance between two directly connected stations.

        Returns:
            Number of connections updated.
        """
        station_a = self._require_station(a)
        station_b = self._require_station(b)
        dist = _positive_int(distance)
        matches = self._find_connections(station_a, station_b, line)
        if not matches:
            raise ValueError(f"no connection found between '{station_a}' and '{station_b}'")
        for conn in matches:
            conn["distance"] = dist
        self.rebuild()
        return len(matches)

    def add_connection(self, a, b, distance, line):
        """Add a direct connection between two existing stations on a line."""
        station_a = self._require_station(a)
        station_b = self._require_station(b)
        if station_a == station_b:
            raise ValueError("a connection needs two different stations")
        dist = _positive_int(distance)
        line_name = self.resolve_line(line) or normalize_text(line)
        if not line_name:
            raise ValueError("line name cannot be empty")
        for station in (station_a, station_b):
            if line_name not in self._stations[station]:
                self._stations[station].append(line_name)
        self._connections.append(self._make_connection(station_a, station_b, dist, line_name))
        self.rebuild()

    def add_line(self, name, station_names, distances):
        """Add a new line as an ordered chain of stations.

        Unknown station names are created as new stations.

        Args:
            name: name of the new line.
            station_names: ordered list of at least two station names.
            distances: list of distances (meters) between consecutive stations.

        Returns:
            List of canonical station names on the new line.
        """
        line = normalize_text(name)
        if not line:
            raise ValueError("line name cannot be empty")
        if self.resolve_line(line) is not None:
            raise ValueError(f"line '{line}' already exists")
        stations = [normalize_text(item) for item in station_names]
        if len(stations) < 2:
            raise ValueError("a line needs at least two stations")
        if len(distances) != len(stations) - 1:
            raise ValueError("the number of distances must equal the number of station pairs")
        dists = [_positive_int(value) for value in distances]
        canonical = [self.resolve_station(item) or item for item in stations]
        for station in canonical:
            self._add_station(station, [line])
        for index, dist in enumerate(dists):
            self._connections.append(
                self._make_connection(canonical[index], canonical[index + 1], dist, line)
            )
        self.rebuild()
        return canonical

    def update_station_lines(self, name, lines):
        """Replace the list of lines serving a station."""
        station = self._require_station(name)
        unique = []
        for line in lines:
            text = normalize_text(line)
            if text and text not in unique:
                unique.append(text)
        if not unique:
            raise ValueError("a station must belong to at least one line")
        self._stations[station] = unique
        self.rebuild()

    def rename_station(self, old_name, new_name):
        """Rename a station, keeping its position and connections.

        Returns:
            The new station name.
        """
        old = self._require_station(old_name)
        new = normalize_text(new_name)
        if not new:
            raise ValueError("new station name cannot be empty")
        if new != old and self.resolve_station(new) is not None:
            raise ValueError(f"station '{new}' already exists")
        renamed = {}
        for name, station_lines in self._stations.items():
            renamed[new if name == old else name] = station_lines
        self._stations = renamed
        for conn in self._connections:
            if conn["source"] == old:
                conn["source"] = new
            if conn["dest"] == old:
                conn["dest"] = new
        self.rebuild()
        return new

    # ----- persistence -------------------------------------------------------
    def to_dict(self):
        """Return the current data in the layout of ``subway_data.json``."""
        return {
            "stations": [
                {"name": name, "lines": list(lines)} for name, lines in self._stations.items()
            ],
            "connections": self.connections(),
        }

    def save(self, path=None):
        """Write the current data to a JSON file."""
        save_subway_data(self.to_dict(), path)
