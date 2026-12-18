"""Subway network management.

``SubwayNetwork`` builds the weighted graph from the dataset, assigns integer
station numbers (the caller-side mapping required by ``models.Graph``), and
provides the data update operations: adding lines, modifying stations and
updating distances.
"""

from __future__ import annotations

import json
from datetime import datetime

from data_loader import DATA_FILE_PATH, load_subway_data
from models import Edge, Graph, Line, Station


class SubwayNetwork:
    """In-memory model of the Beijing Subway network.

    Attributes:
        data_file: Path of the dataset the network was loaded from.
        version: Version label of the network data.
        last_updated: Timestamp of the last modification.
        station_to_number: dict mapping station name -> station number.
        number_to_station: list mapping station number -> station name.
        lines: dict mapping line name -> list of station names on that line.
        graph: Graph holding the adjacency lists and station lines.
    """

    VERSION = "1.0"

    def __init__(self, data=None, data_file=DATA_FILE_PATH):
        self.data_file = data_file
        self.version = self.VERSION
        self.last_updated = datetime.now()
        self.station_to_number = {}
        self.number_to_station = []
        self.lines = {}
        self.graph = Graph()
        if data is None:
            data = load_subway_data(data_file)
        self._build(data)

    # ------------------------------------------------------------------
    # Construction helpers
    # ------------------------------------------------------------------
    def _build(self, data):
        """Populate the network from the raw dataset dictionary."""
        for entry in data.get("stations", []):
            self._register_station(entry["name"], entry.get("lines", []))
        for conn in data.get("connections", []):
            self._add_connection(
                conn["source"], conn["dest"], int(conn["distance"]), conn["line"]
            )

    def _register_station(self, name, lines):
        """Create a station if needed and merge the given line memberships."""
        if not isinstance(name, str) or not name.strip():
            raise ValueError("station name must be a non-empty string")
        if name not in self.station_to_number:
            number = len(self.number_to_station)
            self.station_to_number[name] = number
            self.number_to_station.append(name)
            self.graph.add_vertex(number)
            self.graph.set_station_lines(name, [])
        current = self.graph.station_lines[name]
        for line in lines:
            if line not in current:
                current.append(line)
            members = self.lines.setdefault(line, [])
            if name not in members:
                members.append(name)

    def _add_connection(self, station_a, station_b, distance, line):
        """Add a connection between two stations on a line (duplicates are ignored)."""
        if station_a == station_b:
            raise ValueError(f"connection from '{station_a}' to itself is not allowed")
        if isinstance(distance, bool) or not isinstance(distance, (int, float)) or distance <= 0:
            raise ValueError(f"invalid distance {distance!r} between '{station_a}' and '{station_b}'")
        self._register_station(station_a, [line])
        self._register_station(station_b, [line])
        num_a = self.station_to_number[station_a]
        num_b = self.station_to_number[station_b]
        for edge in self.graph.adjacency_list[num_a]:
            if edge.dest == num_b and edge.line == line:
                return
        self.graph.add_edge(Edge(num_a, num_b, distance, line))

    def _touch(self):
        """Update the last modification timestamp."""
        self.last_updated = datetime.now()

    # ------------------------------------------------------------------
    # Queries
    # ------------------------------------------------------------------
    def number_of(self, name):
        """Return the station number for a station name (KeyError if unknown)."""
        return self.station_to_number[name]

    def name_of(self, number):
        """Return the station name for a station number."""
        return self.number_to_station[number]

    def has_station(self, name):
        """Return True if the station exists."""
        return name in self.station_to_number

    def station_names(self):
        """Return all station names sorted alphabetically."""
        return sorted(self.station_to_number)

    def line_names(self):
        """Return all line names sorted alphabetically."""
        return sorted(self.lines)

    def standardize_station_name(self, raw_name):
        """Map user input onto an official station name.

        Matching ignores surrounding whitespace, repeated inner spaces and
        letter case, and accepts an optional trailing "站".

        Returns:
            str: The official name, or None if no station matches.
        """
        if not isinstance(raw_name, str):
            return None
        text = " ".join(raw_name.split())
        if not text:
            return None
        if text in self.station_to_number:
            return text
        folded = {name.casefold(): name for name in self.station_to_number}
        candidates = [text.casefold()]
        if text.endswith("站"):
            candidates.append(text[:-1].strip().casefold())
        for candidate in candidates:
            if candidate in folded:
                return folded[candidate]
        return None

    def get_station(self, name):
        """Return a Station dataclass describing the station."""
        if name not in self.station_to_number:
            raise KeyError(f"station '{name}' does not exist")
        lines = self.graph.station_lines.get(name, [])
        return Station(
            name=name,
            station_id=str(self.station_to_number[name]),
            is_transfer_station=len(lines) > 1,
        )

    def is_transfer_station(self, name):
        """Return True if the station is served by more than one line."""
        return len(self.graph.station_lines.get(name, [])) > 1

    def get_line(self, name):
        """Return a Line dataclass describing the line."""
        if name not in self.lines:
            raise KeyError(f"line '{name}' does not exist")
        return Line(
            name=name,
            line_id=name.lower().replace(" ", "_"),
            station_sequence=list(self.lines[name]),
        )

    def iter_connections(self):
        """Yield every connection once as a dict with station names."""
        for edge in self.graph.iter_undirected_edges():
            yield {
                "source": self.name_of(edge.source),
                "dest": self.name_of(edge.dest),
                "distance": edge.distance,
                "line": edge.line,
            }

    # ------------------------------------------------------------------
    # Data update operations
    # ------------------------------------------------------------------
    def add_line(self, line_name, stations, distances):
        """Add a new line with its ordered stations and inter-station distances.

        Args:
            line_name: Name of the new line (must not exist yet).
            stations: Ordered list of station names (at least two, unique).
            distances: Distances in meters between consecutive stations
                (length must be len(stations) - 1).

        Raises:
            ValueError: If the input is invalid.
        """
        if not isinstance(line_name, str) or not line_name.strip():
            raise ValueError("line name must be a non-empty string")
        line_name = line_name.strip()
        if line_name in self.lines:
            raise ValueError(f"line '{line_name}' already exists")
        stations = list(stations)
        distances = list(distances)
        if len(stations) < 2:
            raise ValueError("a line needs at least two stations")
        if len(set(stations)) != len(stations):
            raise ValueError("station list of a line must not contain duplicates")
        if len(distances) != len(stations) - 1:
            raise ValueError("number of distances must equal number of stations minus one")
        for value in distances:
            if isinstance(value, bool) or not isinstance(value, (int, float)) or value <= 0:
                raise ValueError(f"invalid distance {value!r}")

        for name in stations:
            self._register_station(name, [line_name])
        for index, distance in enumerate(distances):
            self._add_connection(stations[index], stations[index + 1], int(distance), line_name)
        self._touch()

    def modify_station(self, old_name, new_name=None, lines=None):
        """Rename a station and/or change the lines serving it.

        Args:
            old_name: Current official name.
            new_name: New name, or None to keep the name.
            lines: New list of line names, or None to keep the lines.

        Returns:
            str: The station name after modification.

        Raises:
            ValueError: If the station does not exist or the change would
                break the network (name clash, or removing a line that still
                has connections at this station).
        """
        if old_name not in self.station_to_number:
            raise ValueError(f"station '{old_name}' does not exist")
        number = self.station_to_number[old_name]
        target = old_name

        if new_name is not None and new_name.strip() and new_name.strip() != old_name:
            new_name = new_name.strip()
            if new_name in self.station_to_number:
                raise ValueError(f"station '{new_name}' already exists")
            del self.station_to_number[old_name]
            self.station_to_number[new_name] = number
            self.number_to_station[number] = new_name
            self.graph.station_lines[new_name] = self.graph.station_lines.pop(old_name)
            for members in self.lines.values():
                for index, member in enumerate(members):
                    if member == old_name:
                        members[index] = new_name
            target = new_name

        if lines is not None:
            new_lines = list(dict.fromkeys(lines))
            if not new_lines:
                raise ValueError("a station must belong to at least one line")
            old_lines = self.graph.station_lines.get(target, [])
            removed = [line for line in old_lines if line not in new_lines]
            for edge in self.graph.adjacency_list[number]:
                if edge.line in removed:
                    raise ValueError(
                        f"cannot remove line '{edge.line}' from '{target}' while connections remain"
                    )
            for line in removed:
                members = self.lines.get(line, [])
                if target in members:
                    members.remove(target)
            self.graph.set_station_lines(target, new_lines)
            for line in new_lines:
                members = self.lines.setdefault(line, [])
                if target not in members:
                    members.append(target)
        self._touch()
        return target

    def update_distance(self, station_a, station_b, distance, line=None):
        """Update the distance of the connection(s) between two stations.

        Args:
            station_a: First station name.
            station_b: Second station name.
            distance: New distance in meters (positive number).
            line: Restrict the update to connections on this line, or None for all.

        Returns:
            int: Number of undirected connections updated.

        Raises:
            ValueError: If stations or connections do not exist or the distance is invalid.
        """
        for name in (station_a, station_b):
            if name not in self.station_to_number:
                raise ValueError(f"station '{name}' does not exist")
        if isinstance(distance, bool) or not isinstance(distance, (int, float)) or distance <= 0:
            raise ValueError("distance must be a positive number of meters")
        num_a = self.station_to_number[station_a]
        num_b = self.station_to_number[station_b]
        count = 0
        for edge in self.graph.adjacency_list[num_a]:
            if edge.dest == num_b and (line is None or edge.line == line):
                edge.distance = distance
                count += 1
        for edge in self.graph.adjacency_list[num_b]:
            if edge.dest == num_a and (line is None or edge.line == line):
                edge.distance = distance
        if count == 0:
            raise ValueError(f"no connection between '{station_a}' and '{station_b}'")
        self._touch()
        return count

    def export_data(self, path):
        """Write the current network to a JSON file in the dataset format."""
        stations = [
            {"name": name, "lines": list(self.graph.station_lines.get(name, []))}
            for name in self.station_names()
        ]
        connections = list(self.iter_connections())
        payload = {"stations": stations, "connections": connections}
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, ensure_ascii=False, indent=2)
        return path
