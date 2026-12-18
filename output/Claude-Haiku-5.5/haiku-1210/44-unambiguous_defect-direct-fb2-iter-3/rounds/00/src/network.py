"""Subway network model: station registry, graph construction and data management.

Responsibilities:
* Build the weighted undirected graph from the dataset, assigning integer
  station numbers (``station_to_number``).
* Standardise user-supplied station names.
* Update data: add lines, modify stations, update distances.
* Run data integrity checks.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Callable, Iterable, Optional

import data_loader
from models import Edge, Graph

# Main lines that must be represented in the network.
MAIN_LINES: tuple[str, ...] = (
    "Line 1",
    "Line 2",
    "Line 4",
    "Line 5",
    "Line 6",
    "Line 8",
    "Line 10",
    "Line 13",
    "Line 14",
    "Line 15",
    "Changping Line",
    "Yizhuang Line",
    "Fangshan Line",
    "Airport Line",
)

MIN_PLAUSIBLE_DISTANCE_M = 100
MAX_PLAUSIBLE_DISTANCE_M = 8000


def _check_distance(distance: object) -> int:
    """Validate that a distance is a positive integer number of meters."""
    if isinstance(distance, bool) or not isinstance(distance, int):
        raise ValueError(f"Distance must be an integer number of meters, got {distance!r}")
    if distance <= 0:
        raise ValueError("Distance must be positive")
    return distance


class SubwayNetwork:
    """In-memory model of the Beijing Subway network.

    Attributes:
        graph: The weighted undirected station graph.
        station_to_number: Mapping from station name to station number.
        number_to_station: List mapping station number to station name.
        line_stations: Mapping from line name to its ordered station names.
    """

    def __init__(self, data: Optional[dict] = None) -> None:
        if data is None:
            data = data_loader.load_subway_data()
        self.graph = Graph()
        self.station_to_number: dict[str, int] = {}
        self.number_to_station: list[str] = []
        self.line_stations: dict[str, list[str]] = {}
        self._normalized_index: dict[str, str] = {}
        self._build(data)

    # ------------------------------------------------------------------
    # Construction
    # ------------------------------------------------------------------
    @staticmethod
    def normalize(name: str) -> str:
        """Return a comparison key for a station or line name.

        Ignores case, whitespace and common separators, and the trailing
        "站" / "station" suffixes.
        """
        text = unicodedata.normalize("NFKC", str(name)).strip().lower()
        text = re.sub(r"[\s\-_·\.]+", "", text)
        for suffix in ("站", "station"):
            if text.endswith(suffix) and len(text) > len(suffix):
                text = text[: -len(suffix)]
        return text

    def _register_station(self, name: str) -> int:
        """Return the number of a station, creating it if necessary."""
        if name in self.station_to_number:
            return self.station_to_number[name]
        number = len(self.number_to_station)
        self.station_to_number[name] = number
        self.number_to_station.append(name)
        self.graph.add_vertex(number)
        if name not in self.graph.station_lines:
            self.graph.set_station_lines(name, [])
        self._normalized_index.setdefault(self.normalize(name), name)
        return number

    def _add_station_line(self, station: str, line: str) -> None:
        """Record that ``station`` is served by ``line``."""
        lines = self.graph.station_lines.setdefault(station, [])
        if line not in lines:
            lines.append(line)

    def _append_line_station(self, line: str, station: str) -> None:
        """Append ``station`` to the ordered station list of ``line``."""
        stations = self.line_stations.setdefault(line, [])
        if station not in stations:
            stations.append(station)

    def _build(self, data: dict) -> None:
        """Populate the graph and registries from the dataset."""
        for entry in data.get("stations", []):
            name = str(entry["name"]).strip()
            self._register_station(name)
            for line in entry.get("lines", []):
                line_name = str(line).strip()
                self._add_station_line(name, line_name)
                self._append_line_station(line_name, name)

        for conn in data.get("connections", []):
            src = str(conn["source"]).strip()
            dst = str(conn["dest"]).strip()
            line = str(conn["line"]).strip()
            distance = _check_distance(int(conn["distance"]))
            a = self._register_station(src)
            b = self._register_station(dst)
            self._add_station_line(src, line)
            self._add_station_line(dst, line)
            self._append_line_station(line, src)
            self._append_line_station(line, dst)
            self.graph.add_edge(Edge(a, b, distance, line))

    # ------------------------------------------------------------------
    # Lookup
    # ------------------------------------------------------------------
    def has_station(self, name: str) -> bool:
        """Return True if the exact station name exists."""
        return name in self.station_to_number

    def standardize(self, name: Optional[str]) -> Optional[str]:
        """Return the official station name matching ``name``, or None.

        Exact matches are preferred; otherwise a normalised comparison is used.
        """
        if name is None:
            return None
        raw = str(name).strip()
        if not raw:
            return None
        if raw in self.station_to_number:
            return raw
        return self._normalized_index.get(self.normalize(raw))

    def number_of(self, name: str) -> int:
        """Return the station number of an official station name."""
        if name not in self.station_to_number:
            raise KeyError(f"Station '{name}' does not exist")
        return self.station_to_number[name]

    def name_of(self, number: int) -> str:
        """Return the station name for a station number."""
        if not 0 <= number < len(self.number_to_station):
            raise KeyError(f"Station number {number} does not exist")
        return self.number_to_station[number]

    def lines_of(self, name: str) -> list[str]:
        """Return the lines serving a station."""
        return self.graph.get_station_lines(name)

    def station_names(self) -> list[str]:
        """Return all station names sorted alphabetically."""
        return sorted(self.station_to_number)

    def line_names(self) -> list[str]:
        """Return all line names sorted alphabetically."""
        return sorted(self.line_stations)

    def transfer_stations(self) -> list[str]:
        """Return the names of stations served by more than one line."""
        return sorted(name for name in self.station_to_number if len(self.lines_of(name)) > 1)

    # ------------------------------------------------------------------
    # Data management
    # ------------------------------------------------------------------
    def add_line(self, line_name: str, station_names: Iterable[str], distances: Iterable[int]) -> str:
        """Add a new line as an ordered sequence of stations.

        Args:
            line_name: Name of the new line; must not already exist.
            station_names: Ordered station names. Existing stations are reused.
            distances: Distance in meters between consecutive stations.

        Returns:
            The canonical name of the new line.
        """
        name = str(line_name).strip()
        if not name:
            raise ValueError("Line name cannot be empty")
        if name in self.line_stations:
            raise ValueError(f"Line '{name}' already exists")

        canonical_names: list[str] = []
        for raw in station_names:
            canon = self.standardize(raw) or str(raw).strip()
            if not canon:
                raise ValueError("Station names cannot be empty")
            if canon in canonical_names:
                raise ValueError(f"Station '{canon}' appears twice on the new line")
            canonical_names.append(canon)
        if len(canonical_names) < 2:
            raise ValueError("A line needs at least two stations")

        distance_list = list(distances)
        if len(distance_list) != len(canonical_names) - 1:
            raise ValueError("Number of distances must be one less than number of stations")
        for distance in distance_list:
            _check_distance(distance)

        numbers: list[int] = []
        for canon in canonical_names:
            self._register_station(canon)
            self._add_station_line(canon, name)
            self._append_line_station(name, canon)
            numbers.append(self.number_of(canon))

        for i, distance in enumerate(distance_list):
            self.graph.add_edge(Edge(numbers[i], numbers[i + 1], distance, name))
        return name

    def modify_station(
        self,
        old_name: str,
        new_name: Optional[str] = None,
        lines: Optional[Iterable[str]] = None,
    ) -> str:
        """Rename a station and/or replace its list of lines.

        Returns:
            The (possibly new) name of the station.
        """
        old = self.standardize(old_name)
        if old is None:
            raise KeyError(f"Station '{old_name}' does not exist")

        target = old
        if new_name is not None and str(new_name).strip() and str(new_name).strip() != old:
            new = str(new_name).strip()
            if self.has_station(new):
                raise ValueError(f"Station '{new}' already exists")
            number = self.station_to_number.pop(old)
            self.station_to_number[new] = number
            self.number_to_station[number] = new
            self.graph.station_lines[new] = self.graph.station_lines.pop(old, [])
            if self._normalized_index.get(self.normalize(old)) == old:
                del self._normalized_index[self.normalize(old)]
            self._normalized_index.setdefault(self.normalize(new), new)
            for stations in self.line_stations.values():
                for i, station in enumerate(stations):
                    if station == old:
                        stations[i] = new
            target = new

        if lines is not None:
            new_lines: list[str] = []
            for line in lines:
                cleaned = str(line).strip()
                if cleaned and cleaned not in new_lines:
                    new_lines.append(cleaned)
            for removed in self.lines_of(target):
                if removed not in new_lines and removed in self.line_stations:
                    if target in self.line_stations[removed]:
                        self.line_stations[removed].remove(target)
            self.graph.station_lines[target] = new_lines
            for line in new_lines:
                self._append_line_station(line, target)
        return target

    def update_distance(self, a: str, b: str, distance: int, line: Optional[str] = None) -> int:
        """Update the distance between two adjacent stations.

        Returns:
            The number of connections updated.
        """
        src = self.standardize(a)
        dst = self.standardize(b)
        if src is None:
            raise KeyError(f"Station '{a}' does not exist")
        if dst is None:
            raise KeyError(f"Station '{b}' does not exist")
        _check_distance(distance)
        updated = self.graph.update_edge_distance(
            self.number_of(src), self.number_of(dst), distance, line
        )
        if updated == 0:
            raise ValueError(f"No connection between '{src}' and '{dst}'")
        return updated

    # ------------------------------------------------------------------
    # Integrity checks
    # ------------------------------------------------------------------
    def _bfs(self, start: int, allowed: Callable[[Edge], bool]) -> set[int]:
        """Return all vertices reachable from ``start`` using edges accepted by ``allowed``."""
        seen = {start}
        stack = [start]
        while stack:
            u = stack.pop()
            for edge in self.graph.adjacent(u):
                if not allowed(edge):
                    continue
                v = edge.other(u)
                if v not in seen:
                    seen.add(v)
                    stack.append(v)
        return seen

    def check_integrity(self) -> dict:
        """Run the data integrity checks.

        Returns:
            A dictionary with keys ``ok`` (bool), ``errors`` (list of str),
            ``warnings`` (list of str) and ``stats`` (dict of counts).
        """
        errors: list[str] = []
        warnings: list[str] = []

        stats = {
            "stations": len(self.station_to_number),
            "connections": self.graph.num_edges(),
            "lines": len(self.line_stations),
            "transfer_stations": len(self.transfer_stations()),
        }

        # 1. Station data coverage: main lines must be present with stations.
        for line in MAIN_LINES:
            stations = self.line_stations.get(line, [])
            if not stations:
                errors.append(f"Main line '{line}' is missing from the network")
            elif len(stations) < 3:
                warnings.append(f"Main line '{line}' has only {len(stations)} stations")

        # 2. Connection integrity.
        seen_pairs: dict[tuple[int, int, str], int] = {}
        for edge in self.graph.edges():
            src_name = self.name_of(edge.source)
            dst_name = self.name_of(edge.dest)
            label = f"{src_name} - {dst_name} ({edge.line})"
            if not isinstance(edge.weight, int) or edge.weight <= 0:
                errors.append(f"Invalid distance {edge.weight!r} on connection {label}")
            if edge.line not in self.lines_of(src_name) or edge.line not in self.lines_of(dst_name):
                warnings.append(f"Connection {label} uses a line not listed for its endpoints")
            key = (min(edge.source, edge.dest), max(edge.source, edge.dest), edge.line)
            seen_pairs[key] = seen_pairs.get(key, 0) + 1
        for (u, v, line), count in seen_pairs.items():
            if count > 1:
                warnings.append(
                    f"Duplicate connection {self.name_of(u)} - {self.name_of(v)} on {line}"
                )

        for vertex in self.graph.vertices():
            if not self.graph.adjacent(vertex):
                warnings.append(f"Station '{self.name_of(vertex)}' has no connections")

        # Connectivity of the whole network.
        remaining = set(self.graph.vertices())
        components = 0
        while remaining:
            start = next(iter(remaining))
            component = self._bfs(start, lambda _e: True)
            remaining -= component
            components += 1
        if components > 1:
            errors.append(f"Network is split into {components} disconnected components")

        # Per-line connectivity.
        for line, stations in self.line_stations.items():
            numbers = [self.station_to_number[s] for s in stations if s in self.station_to_number]
            if not numbers:
                continue
            reached = self._bfs(numbers[0], lambda e, ln=line: e.line == ln)
            missing = [self.name_of(n) for n in numbers if n not in reached]
            if missing:
                warnings.append(
                    f"Line '{line}' is not connected end-to-end; unreachable on the line: "
                    + ", ".join(missing[:5])
                )

        # 3. Distance accuracy (plausibility).
        for edge in self.graph.edges():
            if isinstance(edge.weight, int) and not (
                MIN_PLAUSIBLE_DISTANCE_M <= edge.weight <= MAX_PLAUSIBLE_DISTANCE_M
            ):
                warnings.append(
                    f"Distance {edge.weight} m between {self.name_of(edge.source)} and "
                    f"{self.name_of(edge.dest)} is outside the plausible range"
                )

        return {"ok": not errors, "errors": errors, "warnings": warnings, "stats": stats}
