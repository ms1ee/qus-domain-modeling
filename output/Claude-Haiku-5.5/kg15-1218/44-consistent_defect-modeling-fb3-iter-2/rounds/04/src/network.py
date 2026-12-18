"""Subway network model: station registry, graph construction and data management."""
from __future__ import annotations

import difflib
from typing import Optional

from data_loader import DATA_FILE_PATH
from models import Edge, Graph, Route, Transfer
from pathfinding import PathfindingConfig, ShortestPath

FUZZY_MATCH_CUTOFF = 0.5
MAX_STATION_NAME_SUFFIXES = ("station", "站")


class StationNotFoundError(LookupError):
    """Raised when a station name cannot be resolved."""


class NoRouteError(RuntimeError):
    """Raised when no path exists under the given configuration."""


def normalize_station_name(name: str) -> str:
    """Normalize a station name for matching (case, whitespace and station suffix)."""
    text = "".join(str(name).split()).lower()
    for suffix in MAX_STATION_NAME_SUFFIXES:
        if text.endswith(suffix) and len(text) > len(suffix):
            text = text[: -len(suffix)]
            break
    return text


def _detect_transfers(names: list[str], edges: list[Edge]) -> list[Transfer]:
    """Return the transfer events along a path."""
    transfers: list[Transfer] = []
    for index in range(1, len(edges)):
        previous, current = edges[index - 1], edges[index]
        if previous.line != current.line:
            transfers.append(Transfer(names[index], previous.line, current.line))
    return transfers


def _build_segments(names: list[str], edges: list[Edge]) -> list[tuple[str, str, str]]:
    """Group consecutive edges on the same line into ``(line, start, end)`` segments."""
    segments: list[list[str]] = []
    for index, edge in enumerate(edges):
        if index == 0 or edges[index - 1].line != edge.line:
            segments.append([edge.line, names[index], names[index + 1]])
        else:
            segments[-1][2] = names[index + 1]
    return [(line, start, end) for line, start, end in segments]


class SubwayNetwork:
    """The Beijing Subway network: stations, lines, connections and graph.

    Station numbers are assigned here (the Graph does not assign them).
    """

    def __init__(
        self,
        name: str = "Beijing Subway",
        data_source: str = DATA_FILE_PATH,
        version: str = "1.0",
    ) -> None:
        self.name = name
        self.data_source = data_source
        self.version = version
        self.graph = Graph()
        self.station_to_number: dict[str, int] = {}
        self.number_to_station: dict[int, str] = {}
        # Line name -> ordered list of station names served by the line.
        self.lines: dict[str, list[str]] = {}
        # Station names referenced by connections but missing from the station list.
        self.undeclared_stations: list[str] = []
        self._next_number = 0

    # ----- construction -----------------------------------------------------
    @classmethod
    def from_data(
        cls,
        data: dict,
        name: str = "Beijing Subway",
        data_source: str = DATA_FILE_PATH,
        version: str = "1.0",
    ) -> "SubwayNetwork":
        """Build a network from the parsed subway_data.json content."""
        network = cls(name=name, data_source=data_source, version=version)
        declared: set[str] = set()
        for entry in data.get("stations", []):
            station_name = str(entry["name"]).strip()
            declared.add(station_name)
            network.add_station(station_name, entry.get("lines", []))

        for conn in data.get("connections", []):
            for endpoint in (str(conn["source"]).strip(), str(conn["dest"]).strip()):
                if endpoint not in declared and endpoint not in network.undeclared_stations:
                    network.undeclared_stations.append(endpoint)

        for conn in data.get("connections", []):
            network.add_connection(conn["source"], conn["dest"], conn["distance"], conn["line"])
        return network

    @classmethod
    def load_default(cls) -> "SubwayNetwork":
        """Build the network from the bundled subway_data.json file."""
        from data_loader import load_subway_data

        return cls.from_data(load_subway_data(DATA_FILE_PATH))

    # ----- internal helpers -------------------------------------------------
    def _number_of(self, station_name: str) -> int:
        key = str(station_name).strip()
        if key not in self.station_to_number:
            raise StationNotFoundError(key)
        return self.station_to_number[key]

    def _ensure_station(self, station_name: str) -> int:
        key = str(station_name).strip()
        if not key:
            raise ValueError("Station name cannot be empty")
        if key not in self.station_to_number:
            return self.add_station(key, [])
        return self.station_to_number[key]

    def _register_line(self, line: str, station_name: str) -> None:
        """Record that a station is served by a line."""
        station_lines = self.graph.station_lines.setdefault(station_name, [])
        if line not in station_lines:
            station_lines.append(line)
        sequence = self.lines.setdefault(line, [])
        if station_name not in sequence:
            sequence.append(station_name)

    # ----- station and connection management -------------------------------
    def add_station(self, name: str, lines: Optional[list[str]] = None) -> int:
        """Add a station (or merge lines into an existing one) and return its number."""
        key = str(name).strip()
        if not key:
            raise ValueError("Station name cannot be empty")
        if key not in self.station_to_number:
            number = self._next_number
            self._next_number += 1
            self.station_to_number[key] = number
            self.number_to_station[number] = key
            self.graph.add_node(number)
            self.graph.set_station_lines(key, [])
        existing = self.graph.station_lines.get(key, [])
        merged = existing + [line for line in (lines or []) if line not in existing]
        self.graph.set_station_lines(key, merged)
        for line in merged:
            sequence = self.lines.setdefault(line, [])
            if key not in sequence:
                sequence.append(key)
        return self.station_to_number[key]

    def add_connection(self, source: str, dest: str, distance: float, line: str) -> None:
        """Add a directed connection between two stations."""
        if str(source).strip() == str(dest).strip():
            raise ValueError("A connection must join two different stations")
        value = float(distance)
        if value <= 0:
            raise ValueError("Connection distance must be positive")
        source_number = self._ensure_station(source)
        dest_number = self._ensure_station(dest)
        self.graph.add_edge(Edge(source_number, dest_number, value, line))
        self._register_line(line, str(source).strip())
        self._register_line(line, str(dest).strip())

    def add_line(self, name: str, station_names: list[str], distances: list[float]) -> None:
        """Add a new line running through ``station_names`` in both directions.

        Args:
            name: Line name (must not exist yet).
            station_names: Ordered station names of the line (at least two).
            distances: Distance in meters between consecutive stations.
        """
        if name in self.lines:
            raise ValueError(f"Line '{name}' already exists")
        if len(station_names) < 2:
            raise ValueError("A line needs at least two stations")
        if len(distances) != len(station_names) - 1:
            raise ValueError("Exactly one distance is required between consecutive stations")
        for index in range(len(station_names) - 1):
            first, second = station_names[index], station_names[index + 1]
            self.add_connection(first, second, distances[index], name)
            self.add_connection(second, first, distances[index], name)

    def update_station(
        self,
        name: str,
        new_name: Optional[str] = None,
        lines: Optional[list[str]] = None,
    ) -> None:
        """Modify a station's name and/or the lines it is served by."""
        current = self._number_of(name)
        current_name = str(name).strip()
        if lines is not None:
            new_lines = list(dict.fromkeys(lines))
            old_lines = self.graph.station_lines.get(current_name, [])
            for line in old_lines:
                if line not in new_lines and line in self.lines:
                    if current_name in self.lines[line]:
                        self.lines[line].remove(current_name)
            for line in new_lines:
                sequence = self.lines.setdefault(line, [])
                if current_name not in sequence:
                    sequence.append(current_name)
            self.graph.set_station_lines(current_name, new_lines)

        target = str(new_name).strip() if new_name is not None else current_name
        if target and target != current_name:
            if target in self.station_to_number:
                raise ValueError(f"Station '{target}' already exists")
            self.station_to_number[target] = current
            del self.station_to_number[current_name]
            self.number_to_station[current] = target
            self.graph.station_lines[target] = self.graph.station_lines.pop(current_name, [])
            for line, sequence in self.lines.items():
                self.lines[line] = [target if s == current_name else s for s in sequence]
            if current_name in self.undeclared_stations:
                self.undeclared_stations = [target if s == current_name else s
                                            for s in self.undeclared_stations]

    def update_distance(self, source: str, dest: str, distance: float, line: Optional[str] = None) -> int:
        """Update the distance of connections from ``source`` to ``dest``.

        Returns:
            The number of connections updated.
        """
        value = float(distance)
        if value <= 0:
            raise ValueError("Distance must be positive")
        source_number = self._number_of(source)
        dest_number = self._number_of(dest)
        edges = [edge for edge in self.graph.find_edges(source_number, dest_number)
                 if line is None or edge.line == line]
        if not edges:
            raise ValueError(f"No connection from '{source}' to '{dest}'")
        for edge in edges:
            edge.distance = value
        return len(edges)

    # ----- lookups ----------------------------------------------------------
    def all_station_names(self) -> list[str]:
        """Return all official station names sorted alphabetically."""
        return sorted(self.station_to_number)

    def all_line_names(self) -> list[str]:
        """Return all line names sorted alphabetically."""
        return sorted(self.lines)

    def resolve_station(self, user_input: str) -> str:
        """Map user input to an official station name.

        Exact names win; otherwise matching ignores case, whitespace and the
        "站"/"station" suffix; otherwise the nearest name above a similarity
        cutoff is used.

        Raises:
            StationNotFoundError: If no reasonable match exists.
        """
        text = str(user_input).strip() if user_input is not None else ""
        if not text:
            raise StationNotFoundError(text)
        if text in self.station_to_number:
            return text
        index = {normalize_station_name(name): name for name in self.station_to_number}
        key = normalize_station_name(text)
        if key in index:
            return index[key]
        close = difflib.get_close_matches(key, list(index), n=1, cutoff=FUZZY_MATCH_CUTOFF)
        if close:
            return index[close[0]]
        raise StationNotFoundError(text)

    # ----- routing ----------------------------------------------------------
    def find_route(self, start: str, end: str, config: Optional[PathfindingConfig] = None) -> Route:
        """Compute the route between two official station names.

        Raises:
            StationNotFoundError: If a station is unknown.
            ValueError: If start and end are the same station.
            NoRouteError: If no path satisfies the configuration.
        """
        config = config if config is not None else PathfindingConfig()
        start_number = self._number_of(start)
        end_number = self._number_of(end)
        if start_number == end_number:
            raise ValueError("Starting station cannot be the same as the ending station")

        shortest = ShortestPath(self.graph, start_number, config)
        if not shortest.has_path(end_number):
            if config.max_transfers is not None:
                raise NoRouteError(
                    f"No route from '{start}' to '{end}' within {config.max_transfers} transfer(s)"
                )
            raise NoRouteError(f"No route from '{start}' to '{end}'")

        stations, edges = shortest.path_with_edges(end_number)
        names = [self.number_to_station[number] for number in stations]
        transfers = _detect_transfers(names, edges)
        segments = _build_segments(names, edges)
        involved: list[str] = []
        for edge in edges:
            if edge.line not in involved:
                involved.append(edge.line)
        total = sum(edge.distance for edge in edges)
        return Route(
            station_sequence=names,
            total_distance_m=total,
            transfer_count=len(transfers),
            involved_lines=involved,
            transfers=transfers,
            segments=segments,
        )
