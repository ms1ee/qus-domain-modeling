"""Subway network model: stations, lines, connections and graph construction.

The network keeps its raw data (declared stations and connections) and
rebuilds the weighted graph, the station-number mapping and the line index
after every change, so that data updates are always reflected in queries.
"""

import json

from data_loader import load_subway_data
from models import Edge, Graph

# Canonical main line names (as listed in the PRD) and accepted aliases.
LINE_ALIASES = {
    "Line 1": ["1号线", "Line1"],
    "Line 2": ["2号线", "Line2"],
    "Line 4": ["4号线", "Line4"],
    "Line 5": ["5号线", "Line5"],
    "Line 6": ["6号线", "Line6"],
    "Line 8": ["8号线", "Line8"],
    "Line 10": ["10号线", "Line10"],
    "Line 13": ["13号线", "Line13"],
    "Line 14": ["14号线", "Line14"],
    "Line 15": ["15号线", "Line15"],
    "Changping Line": ["昌平线"],
    "Yizhuang Line": ["亦庄线"],
    "Fangshan Line": ["房山线"],
    "Airport Line": ["机场线"],
}
REQUIRED_MAIN_LINES = tuple(LINE_ALIASES.keys())


def _clean(value) -> str:
    """Convert a raw value to a stripped string ('' for None)."""
    if value is None:
        return ""
    return str(value).strip()


def _norm(text) -> str:
    """Normalize a name for case- and whitespace-insensitive matching."""
    return "".join(str(text).split()).lower()


def _unique(items):
    """Remove duplicates from a list while keeping the original order."""
    result = []
    for item in items:
        if item not in result:
            result.append(item)
    return result


def _make_connection(source, dest, distance, line) -> dict:
    """Create a validated raw connection record."""
    if not source or not dest or not line:
        raise ValueError("a connection requires source, dest and line")
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise ValueError(f"invalid distance {distance!r} for {source} - {dest}")
    return {"source": source, "dest": dest, "distance": distance, "line": line}


class SubwayNetwork:
    """Beijing Subway network model built on top of the weighted Graph.

    Attributes:
        station_to_number: Mapping from station name to station number.
        number_to_station: Mapping from station number to station name.
        station_lines: Mapping from station name to all lines serving it
            (declared lines plus lines seen in connections).
        line_stations: Mapping from line name to the stations it serves.
        graph: The weighted undirected Graph used for path finding.
        undeclared_stations: Station names that only appear in connections.
    """

    def __init__(self, data=None):
        if data is None:
            data = load_subway_data()
        self._declared = {}        # station name -> declared lines (insertion ordered)
        self._connections = []     # raw connection records
        self.undeclared_stations = []
        self.station_to_number = {}
        self.number_to_station = {}
        self.station_lines = {}
        self.line_stations = {}
        self.graph = Graph()
        self._load(data)
        self._rebuild()

    # ----- loading and graph construction ----------------------------------------
    def _load(self, data):
        """Read raw station and connection records from the dataset dict."""
        if not isinstance(data, dict):
            raise ValueError("network data must be a dictionary")

        for item in data.get("stations", []):
            if not isinstance(item, dict):
                raise ValueError("each station entry must be an object")
            name = _clean(item.get("name"))
            if not name:
                raise ValueError("a station entry has no name")
            lines = [_clean(line) for line in item.get("lines", []) if _clean(line)]
            if name in self._declared:
                self._declared[name] = _unique(self._declared[name] + lines)
            else:
                self._declared[name] = _unique(lines)

        for item in data.get("connections", []):
            if not isinstance(item, dict):
                raise ValueError("each connection entry must be an object")
            record = _make_connection(
                _clean(item.get("source")),
                _clean(item.get("dest")),
                item.get("distance"),
                _clean(item.get("line")),
            )
            self._connections.append(record)
            for name in (record["source"], record["dest"]):
                if name not in self._declared:
                    self._declared[name] = []
                    if name not in self.undeclared_stations:
                        self.undeclared_stations.append(name)

    def _rebuild(self):
        """Recompute numbering, graph, station-line and line indexes."""
        self.station_to_number = {}
        self.number_to_station = {}
        self.graph = Graph()

        self.station_lines = {name: list(lines) for name, lines in self._declared.items()}
        for record in self._connections:
            for name in (record["source"], record["dest"]):
                lines = self.station_lines.setdefault(name, [])
                if record["line"] not in lines:
                    lines.append(record["line"])

        for number, name in enumerate(self._declared):
            self.station_to_number[name] = number
            self.number_to_station[number] = name
            self.graph.add_vertex(number)
            self.graph.set_station_lines(name, self.station_lines.get(name, []))

        for record in self._connections:
            source = self.station_to_number[record["source"]]
            dest = self.station_to_number[record["dest"]]
            distance = record["distance"]
            # Non-positive distances and self-loops are reported by the data
            # check and excluded from path finding.
            if source == dest or not distance > 0:
                continue
            self.graph.add_edge(Edge(source, dest, distance, record["line"]))

        self.line_stations = {}
        for name, lines in self.station_lines.items():
            for line in lines:
                self.line_stations.setdefault(line, []).append(name)

    # ----- station queries -------------------------------------------------------
    def station_names(self) -> list:
        """All station names in numbering order."""
        return list(self._declared.keys())

    def has_station(self, name) -> bool:
        """True if the exact station name exists."""
        return _clean(name) in self._declared

    def standardize_station(self, name):
        """Return the official station name matching ``name``, or None.

        Matching ignores surrounding spaces, inner whitespace and letter case.
        """
        text = _clean(name)
        if not text:
            return None
        if text in self._declared:
            return text
        target = _norm(text)
        for station in self._declared:
            if _norm(station) == target:
                return station
        return None

    def get_number(self, name) -> int:
        """Station number of an official station name."""
        return self.station_to_number[name]

    def get_name(self, number) -> str:
        """Official station name of a station number."""
        return self.number_to_station[number]

    def declared_lines(self, name) -> list:
        """Lines listed for the station in the stations section of the data."""
        return list(self._declared.get(name, []))

    def lines_of(self, name) -> list:
        """All lines serving the station (declared and connection-derived)."""
        return list(self.station_lines.get(name, []))

    def transfer_stations(self) -> dict:
        """Stations served by more than one line, mapped to their lines."""
        return {name: list(lines) for name, lines in self.station_lines.items() if len(lines) > 1}

    # ----- line queries ----------------------------------------------------------
    def line_names(self) -> list:
        """Sorted list of all line names."""
        return sorted(self.line_stations.keys())

    def find_line(self, name):
        """Return the line name in the data matching ``name``, or None.

        Accepts the exact line name, a normalized match, or any alias listed in
        ``LINE_ALIASES`` (for example "Line 1" matches "1号线").
        """
        target = _norm(name)
        if not target:
            return None
        for line in self.line_names():
            if _norm(line) == target:
                return line
        for canonical, aliases in LINE_ALIASES.items():
            group = {_norm(canonical)} | {_norm(alias) for alias in aliases}
            if target in group:
                for line in self.line_names():
                    if _norm(line) in group:
                        return line
        return None

    def stations_on_line(self, line) -> list:
        """Stations served by the given line."""
        return list(self.line_stations.get(line, []))

    def connections(self) -> list:
        """Copies of all raw connection records."""
        return [dict(record) for record in self._connections]

    # ----- data updates ----------------------------------------------------------
    def add_line(self, line_name, station_names, distances):
        """Add a new line as an ordered station sequence with segment distances.

        Args:
            line_name: Name of the new line; must not already exist.
            station_names: Ordered list of at least two station names. Existing
                stations are reused (so transfers can be added), unknown ones
                are created.
            distances: Distances in meters between consecutive stations
                (length ``len(station_names) - 1``).

        Raises:
            ValueError: If the input is invalid or the line already exists.
        """
        line = _clean(line_name)
        if not line:
            raise ValueError("line name must not be empty")
        if self.find_line(line) is not None:
            raise ValueError(f"line '{line}' already exists")

        names = []
        for raw in station_names:
            name = self.standardize_station(raw) or _clean(raw)
            if not name:
                raise ValueError("station names must not be empty")
            names.append(name)
        if len(names) < 2:
            raise ValueError("a line needs at least two stations")
        if len(set(names)) != len(names):
            raise ValueError("a line cannot visit the same station twice")
        if len(distances) != len(names) - 1:
            raise ValueError("distances must contain one value per segment")

        new_records = [_make_connection(names[i], names[i + 1], distances[i], line)
                       for i in range(len(names) - 1)]

        for name in names:
            if name not in self._declared:
                self._declared[name] = []
            if line not in self._declared[name]:
                self._declared[name].append(line)
        self._connections.extend(new_records)
        self._rebuild()

    def modify_station(self, old_name, new_name=None, lines=None):
        """Rename a station and/or replace its declared lines.

        Args:
            old_name: Existing station name (matched loosely).
            new_name: New official name, or None to keep the name.
            lines: New list of declared lines, or None to keep them.

        Raises:
            ValueError: If the station does not exist or the new name is taken.
        """
        old = self.standardize_station(old_name)
        if old is None:
            raise ValueError(f"station '{_clean(old_name)}' does not exist")
        new = _clean(new_name) if new_name else old
        if not new:
            raise ValueError("new station name must not be empty")
        existing = self.standardize_station(new)
        if existing is not None and existing != old:
            raise ValueError(f"station '{existing}' already exists")
        new_lines = None
        if lines is not None:
            new_lines = _unique([_clean(line) for line in lines if _clean(line)])

        rebuilt = {}
        for name, declared in self._declared.items():
            if name == old:
                rebuilt[new] = new_lines if new_lines is not None else declared
            else:
                rebuilt[name] = declared
        self._declared = rebuilt
        for record in self._connections:
            if record["source"] == old:
                record["source"] = new
            if record["dest"] == old:
                record["dest"] = new
        self._rebuild()

    def update_distance(self, source_name, dest_name, distance, line=None) -> int:
        """Update the distance of the connection(s) between two stations.

        Args:
            source_name: One station of the segment.
            dest_name: The other station of the segment.
            distance: New distance in meters (positive number).
            line: Optionally restrict the update to connections of this line.

        Returns:
            The number of connection records updated.

        Raises:
            ValueError: If stations or the connection do not exist, or the
                distance is invalid.
        """
        source = self.standardize_station(source_name)
        dest = self.standardize_station(dest_name)
        if source is None or dest is None:
            raise ValueError("both stations must exist")
        if isinstance(distance, bool) or not isinstance(distance, (int, float)) or distance <= 0:
            raise ValueError("distance must be a positive number of meters")
        line_filter = _clean(line) if line else None

        matched = 0
        for record in self._connections:
            pair_matches = {record["source"], record["dest"]} == {source, dest}
            if pair_matches and (line_filter is None or record["line"] == line_filter):
                record["distance"] = distance
                matched += 1
        if matched == 0:
            raise ValueError(f"no connection between '{source}' and '{dest}'")
        self._rebuild()
        return matched

    def save(self, path) -> str:
        """Write the current network data to a JSON file in the dataset format."""
        data = {
            "stations": [{"name": name, "lines": list(self.station_lines.get(name, []))}
                         for name in self._declared],
            "connections": self.connections(),
        }
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(data, fh, ensure_ascii=False, indent=2)
        return path
