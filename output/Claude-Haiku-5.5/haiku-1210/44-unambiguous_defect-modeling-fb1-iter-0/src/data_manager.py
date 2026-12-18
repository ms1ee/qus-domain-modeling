"""Data management: loading, indexing, integrity checking and updating the subway network."""

from __future__ import annotations

import json
import unicodedata
from collections import deque
from typing import Optional

from data_loader import DATA_FILE_PATH, load_subway_data
from errors import DataError, StationNotFoundError
from models import Edge, Graph

_NUMBERED_LINES = (1, 2, 4, 5, 6, 8, 10, 13, 14, 15)

# Lines that must be covered by the dataset (see PRD section 4.1).
REQUIRED_LINES: tuple[str, ...] = tuple(f"Line {n}" for n in _NUMBERED_LINES) + (
    "Changping Line",
    "Yizhuang Line",
    "Fangshan Line",
    "Airport Line",
)

# Alternative (Chinese) names accepted for the same lines.
LINE_ALIASES: dict[str, tuple[str, ...]] = {f"Line {n}": (f"{n}号线",) for n in _NUMBERED_LINES}
LINE_ALIASES.update(
    {
        "Changping Line": ("昌平线",),
        "Yizhuang Line": ("亦庄线",),
        "Fangshan Line": ("房山线",),
        "Airport Line": ("机场线",),
    }
)

# Connections longer than this (meters) produce a warning during integrity checks.
MAX_REASONABLE_DISTANCE = 8000


def normalize_key(text: str) -> str:
    """Return a comparison key: NFKC-normalized, lower-case, letters and digits only."""
    normalized = unicodedata.normalize("NFKC", str(text)).strip().lower()
    return "".join(ch for ch in normalized if ch.isalnum())


def _line_keys(required: str) -> set[str]:
    keys = {normalize_key(required)}
    keys.update(normalize_key(alias) for alias in LINE_ALIASES.get(required, ()))
    return keys


def line_matches(required: str, candidate: str) -> bool:
    """Return True if a dataset line name refers to the required line."""
    return normalize_key(candidate) in _line_keys(required)


class DataManager:
    """Owns the subway network data and the graph built from it.

    Attributes:
        data_file_path: Path of the JSON dataset.
        last_check_result: Result of the most recent integrity check (None if never run).
        stations: Mapping from station name to the lines it is declared on.
        connections: List of connection dicts with source, dest, distance, line.
        graph: The Graph built from the data (None until built).
        station_to_number: Mapping from station name to station number.
        number_to_name: Mapping from station number to station name.
    """

    def __init__(self, data_file_path: str = DATA_FILE_PATH) -> None:
        self.data_file_path = data_file_path
        self.last_check_result: Optional[bool] = None
        self.stations: dict[str, list[str]] = {}
        self.connections: list[dict] = []
        self.graph: Optional[Graph] = None
        self.station_to_number: dict[str, int] = {}
        self.number_to_name: dict[int, str] = {}
        self._lines_map: dict[str, list[str]] = {}
        self._name_index: dict[str, str] = {}

    # ------------------------------------------------------------------ loading
    def load(self, build_graph: bool = True) -> None:
        """Load the dataset from file; optionally build the graph from it."""
        data = load_subway_data(self.data_file_path)
        self._ingest(data)
        if build_graph:
            self.build_graph()

    def _ingest(self, data: dict) -> None:
        """Validate the raw JSON structure and store stations and connections."""
        raw_stations = data.get("stations")
        raw_connections = data.get("connections")
        if not isinstance(raw_stations, list) or not isinstance(raw_connections, list):
            raise DataError("Dataset must contain 'stations' and 'connections' lists")

        stations: dict[str, list[str]] = {}
        for item in raw_stations:
            if not isinstance(item, dict) or not isinstance(item.get("name"), str) or not item["name"].strip():
                raise DataError(f"Malformed station entry: {item!r}")
            name = item["name"].strip()
            lines = item.get("lines", [])
            if not isinstance(lines, list) or not all(isinstance(line, str) for line in lines):
                raise DataError(f"Malformed line list for station '{name}'")
            entry = stations.setdefault(name, [])
            for line in lines:
                if line.strip() and line.strip() not in entry:
                    entry.append(line.strip())

        connections: list[dict] = []
        for item in raw_connections:
            if not isinstance(item, dict):
                raise DataError(f"Malformed connection entry: {item!r}")
            source = item.get("source")
            dest = item.get("dest")
            line = item.get("line")
            distance = item.get("distance")
            if not all(isinstance(v, str) and v.strip() for v in (source, dest, line)):
                raise DataError(f"Connection has invalid station or line names: {item!r}")
            if isinstance(distance, bool) or not isinstance(distance, (int, float)):
                raise DataError(f"Connection distance must be a number: {item!r}")
            connections.append(
                {
                    "source": source.strip(),
                    "dest": dest.strip(),
                    "distance": distance,
                    "line": line.strip(),
                }
            )

        self.stations = stations
        self.connections = connections

    # ------------------------------------------------------------ graph building
    def build_graph(self) -> None:
        """Rebuild the station numbering, the graph and the lookup indexes."""
        lines_map: dict[str, list[str]] = {name: list(lines) for name, lines in self.stations.items()}
        for conn in self.connections:
            for end in (conn["source"], conn["dest"]):
                entry = lines_map.setdefault(end, [])
                if conn["line"] not in entry:
                    entry.append(conn["line"])

        numbering = {name: index for index, name in enumerate(lines_map, start=1)}
        graph = Graph()
        for name, lines in lines_map.items():
            graph.add_node(numbering[name])
            graph.set_station_lines(name, lines)
        for conn in self.connections:
            try:
                graph.add_edge(
                    Edge(numbering[conn["source"]], numbering[conn["dest"]], conn["distance"], conn["line"])
                )
            except ValueError as exc:
                raise DataError(f"Invalid connection {conn['source']} -> {conn['dest']}: {exc}") from exc

        self._lines_map = lines_map
        self.station_to_number = numbering
        self.number_to_name = {number: name for name, number in numbering.items()}
        self._name_index = {normalize_key(name): name for name in lines_map}
        self.graph = graph

    # ------------------------------------------------------------------ lookups
    def has_station(self, name: str) -> bool:
        """Return True if the exact station name exists in the network."""
        return name in self.station_to_number

    def number_of(self, name: str) -> int:
        """Return the station number for a standardized station name."""
        try:
            return self.station_to_number[name]
        except KeyError as exc:
            raise StationNotFoundError(f"Station '{name}' does not exist") from exc

    def name_of(self, number: int) -> str:
        """Return the station name for a station number."""
        return self.number_to_name[number]

    def lines_of(self, name: str) -> list[str]:
        """Return the lines serving a station."""
        return list(self._lines_map.get(name, []))

    def station_names(self) -> list[str]:
        """Return all station names in sorted order."""
        return sorted(self.station_to_number)

    def line_names(self) -> list[str]:
        """Return all distinct line names found in stations and connections, sorted."""
        found: set[str] = set()
        for lines in self.stations.values():
            found.update(lines)
        for conn in self.connections:
            found.add(conn["line"])
        return sorted(found)

    def standardize_station(self, raw: str) -> Optional[str]:
        """Map user input to an official station name, or None if no match exists."""
        key = normalize_key(raw)
        if not key:
            return None
        if key in self._name_index:
            return self._name_index[key]
        if key.endswith("站") and key[:-1] in self._name_index:
            return self._name_index[key[:-1]]
        if key + "站" in self._name_index:
            return self._name_index[key + "站"]
        return None

    def standardize_line(self, raw: str) -> Optional[str]:
        """Map user input to an existing line name, or None if no match exists."""
        key = normalize_key(raw)
        if not key:
            return None
        lines = self.line_names()
        for candidate in lines:
            if normalize_key(candidate) == key:
                return candidate
        for required in REQUIRED_LINES:
            if key in _line_keys(required):
                for candidate in lines:
                    if line_matches(required, candidate):
                        return candidate
        return None

    # ------------------------------------------------------------------ updates
    def add_line(
        self,
        line_name: str,
        station_names: list[str],
        connections: list[tuple[str, str, float]],
    ) -> None:
        """Add a new line with its stations and connections, then rebuild the graph.

        Args:
            line_name: Name of the new line (must not already exist).
            station_names: Stations served by the line (new names are created).
            connections: Tuples of (source, dest, distance in meters) on this line.

        Raises:
            ValueError: If the input is invalid.
        """
        if not isinstance(line_name, str) or not line_name.strip():
            raise ValueError("Line name must be a non-empty string")
        line_name = line_name.strip()
        if self.standardize_line(line_name) is not None:
            raise ValueError(f"Line '{line_name}' already exists")
        if not station_names:
            raise ValueError("A new line needs at least one station")
        for name in station_names:
            if not isinstance(name, str) or not name.strip():
                raise ValueError("Station names must be non-empty strings")
        names = {name.strip() for name in station_names}
        for name in names:
            entry = self.stations.setdefault(name, [])
            if line_name not in entry:
                entry.append(line_name)
        for source, dest, distance in connections:
            if source.strip() not in names or dest.strip() not in names:
                raise ValueError(f"Connection {source} -> {dest} uses stations not on line '{line_name}'")
            if isinstance(distance, bool) or not isinstance(distance, (int, float)) or distance <= 0:
                raise ValueError(f"Invalid distance for connection {source} -> {dest}")
            self.connections.append(
                {"source": source.strip(), "dest": dest.strip(), "distance": distance, "line": line_name}
            )
        self.build_graph()

    def update_station_lines(self, name: str, lines: list[str]) -> None:
        """Replace the lines a station is declared on, then rebuild the graph."""
        official = self.standardize_station(name)
        if official is None or official not in self.stations:
            raise StationNotFoundError(f"Station '{name}' does not exist")
        cleaned: list[str] = []
        for line in lines:
            if not isinstance(line, str) or not line.strip():
                raise ValueError("Line names must be non-empty strings")
            if line.strip() not in cleaned:
                cleaned.append(line.strip())
        self.stations[official] = cleaned
        self.build_graph()

    def update_distance(self, source: str, dest: str, distance: float) -> None:
        """Update the distance of all connections between two stations, then rebuild.

        Raises:
            StationNotFoundError: If a station does not exist.
            ValueError: If the distance is invalid or no connection exists.
        """
        src = self.standardize_station(source)
        dst = self.standardize_station(dest)
        if src is None:
            raise StationNotFoundError(f"Station '{source}' does not exist")
        if dst is None:
            raise StationNotFoundError(f"Station '{dest}' does not exist")
        if isinstance(distance, bool) or not isinstance(distance, (int, float)) or distance <= 0:
            raise ValueError("Distance must be a positive number of meters")
        updated = 0
        for conn in self.connections:
            if {conn["source"], conn["dest"]} == {src, dst}:
                conn["distance"] = distance
                updated += 1
        if updated == 0:
            raise ValueError(f"No connection exists between '{src}' and '{dst}'")
        self.build_graph()

    def save(self, path: Optional[str] = None) -> str:
        """Write the current dataset to a JSON file and return the path written."""
        target = path or self.data_file_path
        payload = {
            "stations": [{"name": name, "lines": list(lines)} for name, lines in self.stations.items()],
            "connections": [dict(conn) for conn in self.connections],
        }
        with open(target, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, ensure_ascii=False, indent=2)
        return target

    # ---------------------------------------------------------- integrity check
    def check_integrity(self) -> tuple[bool, list[str]]:
        """Run data coverage, connection and distance checks.

        Returns:
            (ok, messages): ok is False if any error was found. Messages are
            prefixed with ERROR, WARNING or OK.
        """
        errors: list[str] = []
        warnings: list[str] = []
        infos: list[str] = []
        all_lines = set(self.line_names())

        # 1. Coverage of representative lines.
        for required in REQUIRED_LINES:
            if not any(line_matches(required, line) for line in all_lines):
                errors.append(f"Required line '{required}' is missing from the data")
                continue
            count = sum(
                1
                for lines in self.stations.values()
                if any(line_matches(required, line) for line in lines)
            )
            if count < 2:
                errors.append(f"Line '{required}' has only {count} station(s) in the data")
            else:
                infos.append(f"Line '{required}' is covered by {count} stations")

        # 2. Connection integrity and 3. distance accuracy.
        adjacency: dict[str, set[str]] = {name: set() for name in self.stations}
        seen_keys: set[tuple[str, str, str]] = set()
        for index, conn in enumerate(self.connections, start=1):
            src, dst, line, distance = conn["source"], conn["dest"], conn["line"], conn["distance"]
            label = f"connection #{index} ({src} -> {dst}, {line})"
            if src not in self.stations:
                errors.append(f"{label}: unknown station '{src}'")
            if dst not in self.stations:
                errors.append(f"{label}: unknown station '{dst}'")
            if src == dst:
                errors.append(f"{label}: source and destination are the same station")
            for end in (src, dst):
                if end in self.stations and line not in self.stations[end]:
                    errors.append(f"{label}: station '{end}' is not declared on line '{line}'")
            if distance <= 0:
                errors.append(f"{label}: distance must be positive, got {distance}")
            elif distance > MAX_REASONABLE_DISTANCE:
                warnings.append(f"{label}: distance {distance} m is unusually large")
            key = (min(src, dst), max(src, dst), line)
            if key in seen_keys:
                warnings.append(f"{label}: duplicate connection")
            seen_keys.add(key)
            if src in adjacency and dst in adjacency and src != dst:
                adjacency[src].add(dst)
                adjacency[dst].add(src)

        # Connectivity from the first declared station.
        if self.stations:
            start = next(iter(self.stations))
            visited = {start}
            queue = deque([start])
            while queue:
                current = queue.popleft()
                for neighbour in adjacency[current]:
                    if neighbour not in visited:
                        visited.add(neighbour)
                        queue.append(neighbour)
            for name in self.stations:
                if name in visited:
                    continue
                if not adjacency[name]:
                    warnings.append(f"station '{name}' has no connections")
                else:
                    errors.append(f"station '{name}' is not reachable from the rest of the network")

        ok = not errors
        self.last_check_result = ok
        messages = [f"ERROR: {msg}" for msg in errors]
        messages += [f"WARNING: {msg}" for msg in warnings]
        messages += [f"OK: {msg}" for msg in infos]
        messages.append(
            f"Summary: {len(self.stations)} stations, {len(self.connections)} connections, "
            f"{len(errors)} error(s), {len(warnings)} warning(s)"
        )
        return ok, messages
