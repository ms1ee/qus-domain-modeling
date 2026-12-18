"""
Data loading and subway network data management.

Reads the Beijing Subway dataset from subway_data.json, builds the weighted
graph, and offers update operations (new lines, station edits,
distance updates).

Connections are treated as bidirectional track segments: if a connection is
listed in only one direction, the reverse direction is added automatically
so that passengers can travel along the line both ways.
"""

import json
import os

from models import Edge, Graph, Line, Station

# Absolute path of the bundled dataset, valid from any working directory.
DATA_FILE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "subway_data.json")


class SubwayDataError(Exception):
    """Raised when the subway data file is missing or malformed."""


def _clean(value):
    """Normalise a name: strip and collapse internal whitespace."""
    if value is None:
        return ""
    return " ".join(str(value).split())


def _line_id(name):
    """Build a stable identifier for a line name, e.g. 'Line 1' -> 'line_1'."""
    return name.lower().replace(" ", "_")


def load_subway_data(path=DATA_FILE_PATH):
    """
    Load and minimally validate the subway dataset.

    Returns the parsed JSON content as a dict with the keys
    'stations' and 'connections'.
    """
    try:
        with open(path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
    except FileNotFoundError as exc:
        raise SubwayDataError(f"Subway data file not found: {path}") from exc
    except json.JSONDecodeError as exc:
        raise SubwayDataError(f"Subway data file is not valid JSON: {exc}") from exc
    except OSError as exc:
        raise SubwayDataError(f"Cannot read subway data file: {exc}") from exc

    if not isinstance(data, dict) or "stations" not in data or "connections" not in data:
        raise SubwayDataError("Subway data must contain 'stations' and 'connections' keys")
    return data


class DataManager:
    """
    Owns the subway network: the graph, station-number mapping, line data and
    the raw connection records used by integrity checks.
    """

    def __init__(self, data_source_path=DATA_FILE_PATH):
        self.data_source_path = data_source_path
        self._reset()

    def _reset(self):
        """Clear all network state."""
        self.graph = Graph()
        self.station_to_number = {}   # station name -> station number
        self.number_to_station = {}   # station number -> station name
        self.connection_records = []  # list of dicts with names and distance
        self.line_sequences = {}      # line name -> ordered list of station names
        self._next_number = 0

    # ------------------------------------------------------------------
    # Loading
    # ------------------------------------------------------------------
    def load(self):
        """Load the dataset from the configured data source path."""
        self.build_network(load_subway_data(self.data_source_path))

    def build_network(self, data):
        """Build the graph and lookup tables from a parsed dataset dict."""
        self._reset()
        if not isinstance(data, dict):
            raise SubwayDataError("Subway data must be a JSON object")

        for entry in data.get("stations", []):
            name = _clean(entry.get("name"))
            if not name:
                raise SubwayDataError("Station entry without a name")
            lines = [_clean(line) for line in entry.get("lines", [])]
            self._register_station(name, lines)

        # First pass: parse every connection.
        parsed = []
        for index, conn in enumerate(data.get("connections", [])):
            try:
                source = _clean(conn["source"])
                dest = _clean(conn["dest"])
                line = _clean(conn["line"])
                distance = int(conn["distance"])
            except (KeyError, TypeError, ValueError) as exc:
                raise SubwayDataError(f"Malformed connection at index {index}: {exc}") from exc
            parsed.append((source, dest, distance, line))

        # Second pass: add listed connections, plus the reverse direction of any
        # connection whose reverse is not listed, so that travel is possible both ways.
        listed = {(src, dst, line) for src, dst, _, line in parsed}
        for source, dest, distance, line in parsed:
            try:
                self._add_connection(source, dest, distance, line)
                if (dest, source, line) not in listed:
                    self._add_connection(dest, source, distance, line)
            except ValueError as exc:
                raise SubwayDataError(
                    f"Invalid connection {source} -> {dest} ({line}): {exc}") from exc

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------
    def _register_station(self, name, lines=()):
        """Create the station if needed, merge in the given lines, return its number."""
        if name not in self.station_to_number:
            number = self._next_number
            self._next_number += 1
            self.station_to_number[name] = number
            self.number_to_station[number] = name
            self.graph.add_vertex(number)
            self.graph.set_station_lines(name, [])
        current = self.graph.station_lines[name]
        for line in lines:
            if line and line not in current:
                current.append(line)
        return self.station_to_number[name]

    def _add_connection(self, source, dest, distance, line):
        """Add one directed connection and keep records and line sequences in sync."""
        src_no = self._register_station(source)
        dst_no = self._register_station(dest)
        self.graph.add_edge(Edge(src_no, dst_no, distance, line))
        self.connection_records.append({
            "source": source,
            "dest": dest,
            "distance": distance,
            "line": line,
        })
        sequence = self.line_sequences.setdefault(line, [])
        for name in (source, dest):
            if name not in sequence:
                sequence.append(name)

    # ------------------------------------------------------------------
    # Lookup API
    # ------------------------------------------------------------------
    def number_of(self, name):
        """Return the station number for a name, or None if unknown."""
        return self.station_to_number.get(name)

    def name_of(self, number):
        """Return the station name for a station number."""
        return self.number_to_station[number]

    def station_names(self):
        """Return all station names sorted alphabetically."""
        return sorted(self.station_to_number)

    def line_names(self):
        """Return all line names sorted alphabetically."""
        names = set(self.line_sequences)
        for lines in self.graph.station_lines.values():
            names.update(lines)
        return sorted(names)

    def get_station(self, name):
        """Return a Station object for a station name."""
        if name not in self.station_to_number:
            raise KeyError(f"Unknown station: {name}")
        return Station(
            name=name,
            station_id=str(self.station_to_number[name]),
            is_transfer=len(self.graph.station_lines.get(name, [])) > 1,
        )

    def get_line(self, name):
        """Return a Line object with its ordered station sequence."""
        if name not in self.line_names():
            raise KeyError(f"Unknown line: {name}")
        sequence = [self.get_station(station)
                    for station in self.line_sequences.get(name, [])]
        return Line(name=name, line_id=_line_id(name), station_sequence=sequence)

    # ------------------------------------------------------------------
    # Update API
    # ------------------------------------------------------------------
    def add_station(self, name, lines=()):
        """Add a brand-new station with its lines. Returns its station number."""
        name = _clean(name)
        if not name:
            raise ValueError("Station name must not be empty")
        if name in self.station_to_number:
            raise ValueError(f"Station already exists: {name}")
        return self._register_station(name, [_clean(line) for line in lines])

    def add_line(self, line_name, station_names, distances):
        """
        Add a new line as an ordered sequence of stations.

        Consecutive stations are connected in both directions (new lines are
        operated in both directions). `distances[i]` is the distance in meters
        between station i and station i+1.
        """
        line_name = _clean(line_name)
        if not line_name:
            raise ValueError("Line name must not be empty")
        if line_name in self.line_names():
            raise ValueError(f"Line already exists: {line_name}")
        names = [_clean(name) for name in station_names]
        if len(names) < 2:
            raise ValueError("A line needs at least two stations")
        if len(set(names)) != len(names):
            raise ValueError("A line cannot contain duplicate stations")
        if len(distances) != len(names) - 1:
            raise ValueError("Number of distances must be one less than number of stations")
        distances = [int(d) for d in distances]
        if any(d <= 0 for d in distances):
            raise ValueError("Distances must be positive")

        for name in names:
            self._register_station(name, [line_name])
        for i, distance in enumerate(distances):
            self._add_connection(names[i], names[i + 1], distance, line_name)
            self._add_connection(names[i + 1], names[i], distance, line_name)

    def modify_station(self, old_name, new_name=None, lines=None):
        """
        Rename a station and/or replace its line list.

        Station numbers and edges are preserved across the rename.
        """
        old = _clean(old_name)
        if old not in self.station_to_number:
            raise KeyError(f"Unknown station: {old}")
        number = self.station_to_number[old]
        new = _clean(new_name) if new_name else old
        if not new:
            raise ValueError("New station name must not be empty")

        if new != old:
            if new in self.station_to_number:
                raise ValueError(f"Station already exists: {new}")
            del self.station_to_number[old]
            self.station_to_number[new] = number
            self.number_to_station[number] = new
            self.graph.station_lines[new] = self.graph.station_lines.pop(old)
            for record in self.connection_records:
                if record["source"] == old:
                    record["source"] = new
                if record["dest"] == old:
                    record["dest"] = new
            for sequence in self.line_sequences.values():
                for i, name in enumerate(sequence):
                    if name == old:
                        sequence[i] = new

        if lines is not None:
            self.graph.set_station_lines(new, [_clean(line) for line in lines])

    def update_distance(self, source_name, dest_name, distance, line=None,
                        both_directions=True):
        """
        Update the distance of a connection between two stations.

        Returns the number of edges updated. Raises KeyError if no matching
        connection exists.
        """
        distance = int(distance)
        if distance <= 0:
            raise ValueError("Distance must be positive")
        src = self.number_of(_clean(source_name))
        dst = self.number_of(_clean(dest_name))
        if src is None or dst is None:
            raise KeyError("Unknown station in distance update")

        changed = self.graph.update_edge_distance(src, dst, distance, line)
        if both_directions:
            changed += self.graph.update_edge_distance(dst, src, distance, line)
        if changed == 0:
            raise KeyError(f"No connection between {source_name} and {dest_name}")

        for record in self.connection_records:
            pair_match = ((record["source"], record["dest"]) == (source_name, dest_name)
                          or (both_directions
                              and (record["source"], record["dest"]) == (dest_name, source_name)))
            if pair_match and (line is None or record["line"] == line):
                record["distance"] = distance
        return changed
