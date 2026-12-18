"""Subway network model.

Builds the weighted undirected graph from the dataset, maintains the
station-name <-> station-number mappings, standardizes user-entered names,
and supports data updates (adding lines, modifying stations, updating distances).
"""

from __future__ import annotations

import unicodedata

from models import Edge, Graph, StationNotFoundError


def _basic_normalize(text) -> str:
    """Apply Unicode NFKC normalization, strip, remove whitespace and casefold."""
    text = unicodedata.normalize("NFKC", str(text)).strip()
    return "".join(text.split()).casefold()


def normalize_station_name(name) -> str:
    """Return a comparison key for a station name (ignores case, spaces and a trailing '站')."""
    text = _basic_normalize(name)
    if len(text) > 1 and text.endswith("站"):
        text = text[:-1]
    return text


def normalize_line_name(name) -> str:
    """Return a comparison key for a line name (ignores case and spaces)."""
    return _basic_normalize(name)


class SubwayNetwork:
    """Container for the subway graph plus its station and line metadata.

    Attributes:
        graph: the Graph instance holding adjacency lists and station lines.
        station_to_number: station name -> station number.
        number_to_station: station number -> station name.
    """

    def __init__(self, data=None):
        self.graph = Graph()
        self.station_to_number = {}
        self.number_to_station = {}
        self._next_number = 0
        if data is not None:
            self._load(data)

    # ----- construction ---------------------------------------------------
    def _load(self, data):
        for station in data.get("stations", []):
            self.add_station(station["name"], station.get("lines", []))
        for conn in data.get("connections", []):
            self.add_connection(conn["source"], conn["dest"], conn["distance"], conn["line"])

    def add_station(self, name, lines=()) -> int:
        """Add a station (or merge lines into an existing one) and return its number."""
        name = str(name).strip()
        if not name:
            raise ValueError("station name must not be empty")
        if name in self.station_to_number:
            number = self.station_to_number[name]
            merged = list(self.graph.station_lines.get(name, []))
            for line in lines:
                if line not in merged:
                    merged.append(line)
            self.graph.set_station_lines(name, merged)
            return number
        number = self._next_number
        self._next_number += 1
        self.station_to_number[name] = number
        self.number_to_station[number] = name
        self.graph.add_vertex(number)
        self.graph.set_station_lines(name, list(lines))
        return number

    def add_connection(self, source, dest, distance, line) -> Edge:
        """Add a bidirectional connection between two existing stations."""
        a = self.get_number(source)
        b = self.get_number(dest)
        edge = Edge(a, b, distance, line)
        self.graph.add_edge(edge)
        return edge

    # ----- lookup ---------------------------------------------------------
    def has_station(self, name) -> bool:
        return str(name).strip() in self.station_to_number

    def get_number(self, name) -> int:
        """Return the station number for an exact station name."""
        key = str(name).strip()
        if key not in self.station_to_number:
            raise StationNotFoundError(f"Station '{name}' does not exist")
        return self.station_to_number[key]

    def get_name(self, number) -> str:
        """Return the station name for a station number."""
        if number not in self.number_to_station:
            raise StationNotFoundError(f"Station number {number} does not exist")
        return self.number_to_station[number]

    def station_names(self) -> list:
        """Return all station names in station-number order."""
        return [self.number_to_station[n] for n in sorted(self.number_to_station)]

    def lines(self) -> list:
        """Return a sorted list of all line names in the network."""
        names = set()
        for line_list in self.graph.station_lines.values():
            names.update(line_list)
        for edge in self.graph.edges():
            names.add(edge.line)
        return sorted(names)

    def resolve_station(self, name):
        """Standardize a user-entered station name.

        Returns the canonical station name, or None if no station matches.
        """
        raw = str(name).strip()
        if not raw:
            return None
        if raw in self.station_to_number:
            return raw
        key = normalize_station_name(raw)
        for canonical in self.station_to_number:
            if normalize_station_name(canonical) == key:
                return canonical
        return None

    def resolve_line(self, name):
        """Standardize a user-entered line name; returns canonical name or None."""
        key = normalize_line_name(name)
        if not key:
            return None
        for line in self.lines():
            if normalize_line_name(line) == key:
                return line
        return None

    # ----- data management ------------------------------------------------
    def add_line(self, line_name, station_names, distances):
        """Add a new line described by an ordered station sequence.

        Args:
            line_name: name of the new line; must not already exist.
            station_names: ordered list of station names along the line.
                Unknown stations are created; known ones gain the line.
            distances: distances in meters between consecutive stations
                (length must be len(station_names) - 1).
        """
        line_name = str(line_name).strip()
        if not line_name:
            raise ValueError("line name must not be empty")
        if self.resolve_line(line_name) is not None:
            raise ValueError(f"line '{line_name}' already exists")
        if len(station_names) < 2:
            raise ValueError("a line needs at least two stations")
        if len(distances) != len(station_names) - 1:
            raise ValueError("number of distances must be one less than number of stations")
        for name in station_names:
            self.add_station(name, [line_name])
        for i, distance in enumerate(distances):
            self.add_connection(station_names[i], station_names[i + 1], distance, line_name)

    def modify_station(self, name, new_name=None, lines=None) -> str:
        """Modify a station's name and/or its serving lines.

        Returns the (possibly new) canonical station name.
        """
        canonical = self.resolve_station(name)
        if canonical is None:
            raise StationNotFoundError(f"Station '{name}' does not exist")
        if lines is not None:
            self.graph.set_station_lines(canonical, list(lines))
        if new_name is not None:
            new_name = str(new_name).strip()
            if not new_name:
                raise ValueError("new station name must not be empty")
            if new_name != canonical:
                if new_name in self.station_to_number:
                    raise ValueError(f"station '{new_name}' already exists")
                number = self.station_to_number.pop(canonical)
                self.station_to_number[new_name] = number
                self.number_to_station[number] = new_name
                self.graph.station_lines[new_name] = self.graph.station_lines.pop(canonical, [])
                canonical = new_name
        return canonical

    def update_distance(self, a, b, distance, line=None) -> int:
        """Update the distance between two adjacent stations.

        Returns the number of connections updated (0 if none exist).
        """
        if isinstance(distance, bool) or not isinstance(distance, (int, float)) or distance < 0:
            raise ValueError("distance must be a non-negative number of meters")
        na = self.get_number(a)
        nb = self.get_number(b)
        return self.graph.update_distance(na, nb, distance, line)

    def to_dict(self) -> dict:
        """Export the network back to the dataset JSON structure."""
        stations = [
            {"name": name, "lines": list(self.graph.station_lines.get(name, []))}
            for name in self.station_names()
        ]
        connections = [
            {
                "source": self.get_name(edge.source),
                "dest": self.get_name(edge.dest),
                "distance": edge.distance,
                "line": edge.line,
            }
            for edge in self.graph.edges()
        ]
        return {"stations": stations, "connections": connections}
