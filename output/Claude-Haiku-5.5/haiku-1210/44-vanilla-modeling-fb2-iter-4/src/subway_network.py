"""Subway network management: station registry, graph construction, and data updates."""

import math

from errors import DataError, StationNotFoundError
from models import Edge, Graph


def is_valid_distance(value):
    """Return True if ``value`` is a finite, strictly positive number of meters."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    if math.isnan(value) or math.isinf(value):
        return False
    return value > 0


class SubwayNetwork:
    """In-memory model of the Beijing Subway network.

    Station numbers are assigned here (0-based, in station registration order)
    and the weighted undirected ``graph`` is rebuilt whenever data changes.
    """

    def __init__(self, data):
        if not isinstance(data, dict):
            raise DataError("Subway data must be a dictionary")
        self._station_order = []
        self._station_lines = {}
        self._connections = []
        self._lookup = {}
        self.station_to_number = {}
        self.number_to_station = {}
        self.graph = Graph()
        self._load(data)
        self._refresh_lookup()
        self.rebuild_graph()

    # ------------------------------------------------------------------ helpers
    @staticmethod
    def _normalize(name):
        """Collapse whitespace and strip a name; non-strings become empty strings."""
        if not isinstance(name, str):
            return ""
        return " ".join(name.split())

    @staticmethod
    def _unique(items):
        """Return items without duplicates or empty values, preserving order."""
        result = []
        for item in items:
            if item and item not in result:
                result.append(item)
        return result

    def _add_station(self, name, lines=()):
        """Register a station (if new) and merge in the given lines."""
        if name not in self._station_lines:
            self._station_order.append(name)
            self._station_lines[name] = []
        merged = self._station_lines[name]
        for line in lines:
            if line and line not in merged:
                merged.append(line)

    def _refresh_lookup(self):
        """Rebuild the case-insensitive name lookup table."""
        self._lookup = {name.casefold(): name for name in self._station_order}

    def _load(self, data):
        """Populate stations and connections from the raw dataset."""
        for entry in data.get("stations", []):
            if not isinstance(entry, dict):
                raise DataError("Each station entry must be an object")
            name = self._normalize(entry.get("name"))
            if not name:
                raise DataError("Station entry without a valid name")
            raw_lines = entry.get("lines") or []
            lines = [self._normalize(line) for line in raw_lines]
            self._add_station(name, lines)

        for conn in data.get("connections", []):
            if not isinstance(conn, dict):
                raise DataError("Each connection entry must be an object")
            source = self._normalize(conn.get("source"))
            dest = self._normalize(conn.get("dest"))
            line = self._normalize(conn.get("line"))
            for endpoint in (source, dest):
                if endpoint:
                    self._add_station(endpoint)
            self._connections.append(
                {"source": source, "dest": dest, "distance": conn.get("distance"), "line": line}
            )

    def _require(self, name):
        """Return the canonical station name or raise StationNotFoundError."""
        canonical = self.standardize_station_name(name)
        if canonical is None:
            raise StationNotFoundError(self._normalize(name))
        return canonical

    # ------------------------------------------------------------------ queries
    def standardize_station_name(self, name):
        """Map a user-supplied name to the official station name, or None."""
        normalized = self._normalize(name)
        if not normalized:
            return None
        if normalized in self._station_lines:
            return normalized
        key = normalized.casefold()
        if key in self._lookup:
            return self._lookup[key]
        if normalized.endswith("站"):
            return self.standardize_station_name(normalized[:-1])
        return None

    def has_station(self, name):
        """Return True if the name resolves to an official station."""
        return self.standardize_station_name(name) is not None

    def get_station_number(self, name):
        """Return the station number of a station name."""
        canonical = self._require(name)
        return self.station_to_number[canonical]

    def station_names(self):
        """Return all official station names in registration order."""
        return list(self._station_order)

    def lines_of(self, station_name):
        """Return the lines serving a station."""
        canonical = self._require(station_name)
        return list(self._station_lines[canonical])

    def is_transfer_station(self, station_name):
        """Return True if the station is served by more than one line."""
        return len(self.lines_of(station_name)) > 1

    def lines(self):
        """Return a sorted list of all line names in the network."""
        names = set()
        for station_lines in self._station_lines.values():
            names.update(station_lines)
        for conn in self._connections:
            if conn["line"]:
                names.add(conn["line"])
        return sorted(names)

    def connections(self):
        """Return a copy of the raw connection records."""
        return [dict(conn) for conn in self._connections]

    # ------------------------------------------------------------------ updates
    def rebuild_graph(self):
        """Reassign station numbers and rebuild the weighted undirected graph.

        Connections with invalid distances or unknown endpoints are skipped here
        (they are reported by the data checker).
        """
        self.station_to_number = {name: idx for idx, name in enumerate(self._station_order)}
        self.number_to_station = {idx: name for name, idx in self.station_to_number.items()}
        graph = Graph()
        for name in self._station_order:
            number = self.station_to_number[name]
            graph.add_node(number)
            graph.set_station_lines(name, self._station_lines[name])
        for conn in self._connections:
            if conn["source"] not in self.station_to_number or conn["dest"] not in self.station_to_number:
                continue
            if not is_valid_distance(conn["distance"]):
                continue
            graph.add_edge(
                Edge(
                    self.station_to_number[conn["source"]],
                    self.station_to_number[conn["dest"]],
                    float(conn["distance"]),
                    conn["line"],
                )
            )
        self.graph = graph

    def add_line(self, line_name, station_names, distances):
        """Add a new line through the given ordered stations.

        Args:
            line_name: Name of the new line.
            station_names: Ordered list of station names (new or existing).
            distances: Distances in meters between consecutive stations.

        Raises:
            DataError: If the input is invalid or the line already exists.
        """
        line = self._normalize(line_name)
        if not line:
            raise DataError("Line name must not be empty")
        if line in self.lines():
            raise DataError(f"Line '{line}' already exists")
        names = []
        for raw in station_names:
            name = self._normalize(raw)
            if not name:
                raise DataError("Station names must not be empty")
            names.append(name)
        if len(names) < 2:
            raise DataError("A new line needs at least two stations")
        if len(distances) != len(names) - 1:
            raise DataError("Number of distances must equal the number of adjacent station pairs")
        for distance in distances:
            if not is_valid_distance(distance):
                raise DataError(f"Invalid distance: {distance}")
        for name in names:
            self._add_station(name, [line])
        for idx, distance in enumerate(distances):
            self._connections.append(
                {"source": names[idx], "dest": names[idx + 1], "distance": distance, "line": line}
            )
        self._refresh_lookup()
        self.rebuild_graph()

    def modify_station(self, station_name, new_name=None, lines=None):
        """Rename a station and/or replace its line affiliations.

        Returns:
            The final official name of the station.
        """
        canonical = self._require(station_name)
        if lines is not None:
            self._station_lines[canonical] = self._unique([self._normalize(l) for l in lines])
        target = canonical
        if new_name is not None:
            new = self._normalize(new_name)
            if not new:
                raise DataError("New station name must not be empty")
            existing = self.standardize_station_name(new)
            if existing is not None and existing != canonical:
                raise DataError(f"Station '{existing}' already exists")
            if new != canonical:
                self._station_order = [new if s == canonical else s for s in self._station_order]
                self._station_lines[new] = self._station_lines.pop(canonical)
                for conn in self._connections:
                    if conn["source"] == canonical:
                        conn["source"] = new
                    if conn["dest"] == canonical:
                        conn["dest"] = new
                target = new
        self._refresh_lookup()
        self.rebuild_graph()
        return target

    def update_distance(self, station_a, station_b, distance):
        """Update the distance of the direct connection between two stations.

        Returns:
            Number of connection records updated.
        """
        a = self._require(station_a)
        b = self._require(station_b)
        if not is_valid_distance(distance):
            raise DataError(f"Invalid distance: {distance}")
        matched = 0
        for conn in self._connections:
            if {conn["source"], conn["dest"]} == {a, b}:
                conn["distance"] = float(distance)
                matched += 1
        if not matched:
            raise DataError(f"No direct connection between '{a}' and '{b}'")
        self.rebuild_graph()
        return matched
