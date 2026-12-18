"""Subway network modelling: builds the graph from raw data and manages it."""

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence

from models import Edge, Graph, Station


@dataclass
class Line:
    """A subway line with its ordered station names."""

    line_id: str
    name: str
    station_sequence: List[str] = field(default_factory=list)


def _normalize(text: str) -> str:
    """Normalize a name for matching: collapse whitespace and ignore case."""
    return " ".join(text.split()).casefold()


class SubwayNetwork:
    """The Beijing Subway network: stations, lines and the weighted graph.

    Station numbers are assigned here (the Graph does not assign them).
    """

    def __init__(self, data_source: str = "") -> None:
        self.data_source = data_source
        self.graph = Graph()
        self.stations_by_name: Dict[str, Station] = {}
        self.station_to_number: Dict[str, int] = {}
        self.number_to_station: Dict[int, Station] = {}
        self.lines: Dict[str, Line] = {}
        self._normalized_stations: Dict[str, str] = {}
        self._normalized_lines: Dict[str, str] = {}

    # ------------------------------------------------------------------ building
    @classmethod
    def from_data(cls, data: dict, data_source: str = "") -> "SubwayNetwork":
        """Build a network from the dictionary loaded from subway_data.json."""
        network = cls(data_source)
        for entry in data.get("stations", []):
            network.add_station(entry["name"], entry.get("lines", []))
        for conn in data.get("connections", []):
            src, dst, line = conn["source"], conn["dest"], conn["line"]
            network.add_station(src, [line])
            network.add_station(dst, [line])
            network.add_connection(src, dst, conn["distance"], line)
        network._rebuild_line_sequences()
        return network

    def add_station(self, name: str, lines: Sequence[str] = ()) -> int:
        """Add a station (or merge lines into an existing one) and return its number."""
        name = name.strip()
        if not name:
            raise ValueError("Station name must not be empty")
        if name in self.station_to_number:
            merged = self.graph.station_lines.get(name, []) + list(lines)
            self.graph.set_station_lines(name, merged)
            for line in lines:
                self._register_line(line)
            return self.station_to_number[name]

        station_id = len(self.number_to_station)
        station = Station(station_id, f"BJ{station_id:04d}", name)
        self.stations_by_name[name] = station
        self.station_to_number[name] = station_id
        self.number_to_station[station_id] = station
        self.graph.add_node(station_id)
        self.graph.set_station_lines(name, lines)
        self._normalized_stations[_normalize(name)] = name
        for line in lines:
            self._register_line(line)
        return station_id

    def add_connection(self, src: str, dst: str, distance: float, line: str) -> bool:
        """Add an undirected connection. Returns False if an identical one already exists."""
        u = self.get_number(src)
        v = self.get_number(dst)
        for existing in self.graph.edges_between(u, v):
            if existing.line == line:
                return False
        self.graph.add_edge(Edge(u, v, distance, line))
        self._register_line(line)
        return True

    def add_line(self, name: str, station_names: Sequence[str], distances: Sequence[float]) -> None:
        """Add a new line with consecutive stations and the distances between them.

        Args:
            name: new line name.
            station_names: ordered station names of the line (new stations are created).
            distances: distances in meters between consecutive stations
                (length must be len(station_names) - 1).
        """
        if name in self.lines:
            raise ValueError(f"Line '{name}' already exists")
        if len(distances) != len(station_names) - 1:
            raise ValueError("Number of distances must be one less than the number of stations")
        self._register_line(name)
        for station in station_names:
            self.add_station(station, [name])
        for a, b, d in zip(station_names, station_names[1:], distances):
            self.add_connection(a, b, d, name)
        self.lines[name].station_sequence = list(station_names)

    # ----------------------------------------------------------------- updating
    def update_station_lines(self, name: str, lines: Sequence[str]) -> None:
        """Replace the line affiliation of an existing station."""
        self.get_number(name)
        self.graph.set_station_lines(name, lines)
        for line in lines:
            self._register_line(line)
        self._rebuild_line_sequences()

    def rename_station(self, old_name: str, new_name: str) -> None:
        """Rename an existing station, keeping its number and connections."""
        new_name = new_name.strip()
        number = self.get_number(old_name)
        if new_name != old_name and new_name in self.station_to_number:
            raise ValueError(f"Station '{new_name}' already exists")
        station = self.stations_by_name.pop(old_name)
        station.name = new_name
        self.stations_by_name[new_name] = station
        del self.station_to_number[old_name]
        self.station_to_number[new_name] = number
        self.number_to_station[number] = station
        lines = self.graph.station_lines.pop(old_name, [])
        self.graph.station_lines[new_name] = lines
        if self._normalized_stations.get(_normalize(old_name)) == old_name:
            del self._normalized_stations[_normalize(old_name)]
        self._normalized_stations[_normalize(new_name)] = new_name
        self._rebuild_line_sequences()

    def update_distance(self, a: str, b: str, distance: float) -> None:
        """Update the distance in meters of every connection between stations a and b."""
        if distance < 0:
            raise ValueError("Distance must be non-negative")
        u, v = self.get_number(a), self.get_number(b)
        edges = self.graph.edges_between(u, v)
        if not edges:
            raise KeyError(f"No connection between '{a}' and '{b}'")
        for edge in edges:
            edge.distance = float(distance)

    # ------------------------------------------------------------------ queries
    def get_number(self, name: str) -> int:
        """Return the station number for an exact station name."""
        if name not in self.station_to_number:
            raise KeyError(f"Unknown station '{name}'")
        return self.station_to_number[name]

    def station_names(self) -> List[str]:
        """Return all official station names."""
        return list(self.station_to_number.keys())

    def line_names(self) -> List[str]:
        """Return all line names."""
        return list(self.lines.keys())

    def resolve_station_name(self, raw: str) -> Optional[str]:
        """Map user input to the official station name, or None if not found.

        Matching ignores case and extra whitespace, and accepts names with or
        without the trailing '站' character.
        """
        key = _normalize(raw)
        candidates = [key]
        if key.endswith("站"):
            candidates.append(key[:-1].rstrip())
        else:
            candidates.append(key + "站")
        for candidate in candidates:
            if candidate in self._normalized_stations:
                return self._normalized_stations[candidate]
        return None

    def resolve_line_name(self, raw: str) -> Optional[str]:
        """Map user input to the official line name, or None if not found."""
        return self._normalized_lines.get(_normalize(raw))

    # ------------------------------------------------------------------ helpers
    def _register_line(self, name: str) -> None:
        """Ensure a line entry exists for ``name``."""
        if name and name not in self.lines:
            self.lines[name] = Line(line_id=f"L{len(self.lines) + 1}", name=name)
            self._normalized_lines[_normalize(name)] = name

    def _rebuild_line_sequences(self) -> None:
        """Recompute each line's ordered station list from station affiliations."""
        for line in self.lines.values():
            line.station_sequence = [
                station for station in self.station_to_number
                if line.name in self.graph.station_lines.get(station, [])
            ]
