"""Subway network model: station registry, weighted graph, and data updates."""

from __future__ import annotations

import json
from typing import Iterable, Optional

from models import Edge, Graph, normalize_line_name


class SubwayNetwork:
    """Holds the station registry and the weighted graph of the subway network.

    Station numbers are assigned here (the Graph does not assign them).

    Attributes:
        graph: The weighted undirected graph.
        station_to_number: Mapping of station name to station number.
        number_to_station: Mapping of station number to station name.
        invalid_connections: Raw connection records that could not be turned into edges
            (kept so that the integrity check can report them).
    """

    def __init__(self) -> None:
        self.graph = Graph()
        self.station_to_number: dict[str, int] = {}
        self.number_to_station: dict[int, str] = {}
        self.invalid_connections: list[dict] = []
        self._next_number = 0

    # ------------------------------------------------------------------ building
    @classmethod
    def from_data(cls, data: dict) -> "SubwayNetwork":
        """Build the network from the parsed subway_data.json content."""
        network = cls()
        for record in data.get("stations", []):
            name = str(record["name"]).strip()
            lines = [str(line) for line in record.get("lines", [])]
            network.get_or_create_station(name, lines)

        for record in data.get("connections", []):
            try:
                source_name = str(record["source"]).strip()
                dest_name = str(record["dest"]).strip()
                line = str(record["line"])
                source = network.get_or_create_station(source_name, [line])
                dest = network.get_or_create_station(dest_name, [line])
                network.graph.add_edge(Edge(source, dest, record["distance"], line))
            except (KeyError, TypeError, ValueError):
                network.invalid_connections.append(record)
        return network

    def get_or_create_station(self, name: str, lines: Optional[Iterable[str]] = None) -> int:
        """Return the number of a station, creating it if it does not exist yet."""
        clean = str(name).strip()
        if not clean:
            raise ValueError("station name must not be empty")
        if clean in self.station_to_number:
            return self.station_to_number[clean]
        number = self._next_number
        self._next_number += 1
        self.station_to_number[clean] = number
        self.number_to_station[number] = clean
        self.graph.add_vertex(number)
        self.graph.set_station_lines(clean, list(lines) if lines else [])
        return number

    # ------------------------------------------------------------------ queries
    def stations(self) -> list[str]:
        """Return all station names, sorted."""
        return sorted(self.station_to_number)

    def station_lines(self, name: str) -> list[str]:
        """Return the lines a station belongs to."""
        return list(self.graph.station_lines.get(name, []))

    def lines(self) -> list[str]:
        """Return all line names known to the network, sorted."""
        found: set[str] = set()
        for lines in self.graph.station_lines.values():
            found.update(lines)
        for edge in self.graph.edges():
            found.add(edge.line)
        return sorted(found)

    def stations_on_line(self, line: str) -> list[str]:
        """Return the names of stations that belong to ``line``."""
        target = normalize_line_name(line)
        return [
            name
            for name in self.station_to_number
            if any(normalize_line_name(item) == target for item in self.station_lines(name))
        ]

    def resolve_station_name(self, name: Optional[str]) -> Optional[str]:
        """Return the official station name matching ``name``, or None.

        Accepts the official name, or the name with/without the trailing "站".
        """
        if name is None:
            return None
        candidate = str(name).strip()
        if not candidate:
            return None
        if candidate in self.station_to_number:
            return candidate
        if candidate.endswith("站"):
            base = candidate[:-1].strip()
            if base in self.station_to_number:
                return base
        else:
            with_suffix = candidate + "站"
            if with_suffix in self.station_to_number:
                return with_suffix
        return None

    # ------------------------------------------------------------------ updates
    @staticmethod
    def _validate_distance(distance: object) -> int:
        if isinstance(distance, bool) or not isinstance(distance, int) or distance <= 0:
            raise ValueError("distance must be a positive integer number of meters")
        return distance

    def _require_station(self, name: str) -> str:
        official = self.resolve_station_name(name)
        if official is None:
            raise ValueError(f"station '{name}' does not exist")
        return official

    def add_connection(self, source_name: str, dest_name: str, distance: int, line: str) -> Edge:
        """Add a connection between two existing stations on ``line``."""
        source_official = self._require_station(source_name)
        dest_official = self._require_station(dest_name)
        dist = self._validate_distance(distance)
        source = self.station_to_number[source_official]
        dest = self.station_to_number[dest_official]
        for existing in self.graph.adj(source):
            if existing.other(source) == dest and normalize_line_name(existing.line) == normalize_line_name(line):
                raise ValueError("this connection already exists; use update_distance to change it")
        edge = Edge(source, dest, dist, str(line))
        self.graph.add_edge(edge)
        return edge

    def add_line(self, line_name: str, station_names: list[str], distances: list[int]) -> None:
        """Add a new line described by an ordered station list and inter-station distances.

        Existing stations listed here are reused (so they become interchange stations);
        unknown stations are created.

        Raises:
            ValueError: If the line already exists or the data is inconsistent.
        """
        line = str(line_name).strip()
        if not line:
            raise ValueError("line name must not be empty")
        if normalize_line_name(line) in {normalize_line_name(item) for item in self.lines()}:
            raise ValueError(f"line '{line}' already exists")
        if len(station_names) < 2:
            raise ValueError("a new line needs at least two stations")
        if len(distances) != len(station_names) - 1:
            raise ValueError("number of distances must be one less than number of stations")
        cleaned_names = [str(name).strip() for name in station_names]
        if any(not name for name in cleaned_names):
            raise ValueError("station names must not be empty")
        if len(set(cleaned_names)) != len(cleaned_names):
            raise ValueError("a line cannot list the same station twice")
        validated = [self._validate_distance(d) for d in distances]

        numbers: list[int] = []
        for name in cleaned_names:
            existing = self.resolve_station_name(name)
            if existing is None:
                numbers.append(self.get_or_create_station(name, [line]))
            else:
                number = self.station_to_number[existing]
                numbers.append(number)
                official = self.number_to_station[number]
                current = self.graph.station_lines.get(official, [])
                if normalize_line_name(line) not in {normalize_line_name(item) for item in current}:
                    self.graph.set_station_lines(official, current + [line])

        for i, dist in enumerate(validated):
            self.graph.add_edge(Edge(numbers[i], numbers[i + 1], dist, line))

    def update_station(self, old_name: str, new_name: Optional[str] = None, lines: Optional[list[str]] = None) -> None:
        """Rename a station and/or replace its list of lines."""
        official = self._require_station(old_name)
        number = self.station_to_number[official]
        current = official

        if new_name is not None:
            new_clean = str(new_name).strip()
            if not new_clean:
                raise ValueError("new station name must not be empty")
            if new_clean != official and new_clean in self.station_to_number:
                raise ValueError(f"station '{new_clean}' already exists")
            if new_clean != official:
                del self.station_to_number[official]
                self.station_to_number[new_clean] = number
                self.number_to_station[number] = new_clean
                self.graph.station_lines[new_clean] = self.graph.station_lines.pop(official, [])
                current = new_clean

        if lines is not None:
            self.graph.set_station_lines(current, [str(line) for line in lines])

    def update_distance(self, source_name: str, dest_name: str, distance: int, line: Optional[str] = None) -> int:
        """Update the distance of existing connection(s) between two stations.

        Returns:
            The number of connections updated.

        Raises:
            ValueError: If no matching connection exists or the distance is invalid.
        """
        source_official = self._require_station(source_name)
        dest_official = self._require_station(dest_name)
        dist = self._validate_distance(distance)
        source = self.station_to_number[source_official]
        dest = self.station_to_number[dest_official]
        count = 0
        for edge in self.graph.adj(source):
            if edge.other(source) != dest:
                continue
            if line is not None and normalize_line_name(edge.line) != normalize_line_name(line):
                continue
            edge.distance = dist
            count += 1
        if count == 0:
            raise ValueError("no matching connection between these stations")
        return count

    # ------------------------------------------------------------------ export
    def to_data(self) -> dict:
        """Return the network in the same structure as subway_data.json."""
        stations = [
            {"name": name, "lines": self.station_lines(name)}
            for name in (self.number_to_station[n] for n in sorted(self.number_to_station))
        ]
        connections = [
            {
                "source": self.number_to_station[edge.source],
                "dest": self.number_to_station[edge.dest],
                "distance": edge.distance,
                "line": edge.line,
            }
            for edge in self.graph.edges()
        ]
        return {"stations": stations, "connections": connections}

    def save(self, path: str) -> None:
        """Write the current network to a JSON file in subway_data.json format."""
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(self.to_data(), handle, ensure_ascii=False, indent=2)
