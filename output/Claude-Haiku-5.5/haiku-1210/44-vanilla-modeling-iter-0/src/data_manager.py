"""Data management: builds the subway graph from the data file and supports updates.

Responsibilities:
    * load station/connection data and build the Graph,
    * standardise and validate user-supplied station and line names,
    * add new lines, modify stations and update inter-station distances.
"""
from __future__ import annotations

import difflib
import re
from typing import Dict, List, Optional, Sequence

from data_loader import DATA_FILE_PATH, load_subway_data
from models import Edge, Graph


class StationNotFoundError(ValueError):
    """Raised when a station name does not exist in the network."""


def _normalize(text: str) -> str:
    """Normalise a name for lenient comparison (case, spaces, hyphens, apostrophes, trailing 站)."""
    compact = re.sub(r"[\s\-'’_·]", "", text).lower()
    if compact.endswith("站"):
        compact = compact[:-1]
    return compact


class DataManager:
    """Owns the subway Graph and the station/line name registry.

    Attributes:
        data_source_path: Path of the JSON data file used to build the network.
        graph: The weighted undirected Graph of the network.
        load_warnings: Non-fatal problems found while loading the data file.
    """

    def __init__(self, data_source_path: str = DATA_FILE_PATH) -> None:
        self.data_source_path = data_source_path
        self.graph = Graph()
        self.load_warnings: List[str] = []
        raw = load_subway_data(data_source_path)
        self._build_graph(raw)

    # ----------------------------------------------------------- construction
    def _build_graph(self, raw: dict) -> None:
        """Create stations and edges from the parsed JSON content."""
        for entry in raw.get("stations", []):
            try:
                name = " ".join(str(entry["name"]).split())
                lines = [str(x).strip() for x in entry.get("lines", [])]
            except (KeyError, TypeError) as exc:
                self.load_warnings.append(f"Malformed station entry {entry!r}: {exc}")
                continue
            self._ensure_station(name, lines)

        for conn in raw.get("connections", []):
            try:
                src = " ".join(str(conn["source"]).split())
                dst = " ".join(str(conn["dest"]).split())
                distance = int(conn["distance"])
                line = str(conn["line"]).strip()
            except (KeyError, TypeError, ValueError) as exc:
                self.load_warnings.append(f"Malformed connection entry {conn!r}: {exc}")
                continue
            if src == dst:
                self.load_warnings.append(f"Self-loop connection at '{src}' ignored")
                continue
            self._ensure_station(src, [line])
            self._ensure_station(dst, [line])
            u = self.graph.station_to_number[src]
            v = self.graph.station_to_number[dst]
            if self.graph.has_edge(u, v, line):
                self.load_warnings.append(f"Duplicate connection {src} - {dst} on {line} ignored")
                continue
            self.graph.add_edge(Edge(u, v, distance, line))

    def _next_number(self) -> int:
        """Return the next free station number."""
        return max(self.graph.number_to_station.keys(), default=-1) + 1

    def _ensure_station(self, name: str, lines: Sequence[str]) -> int:
        """Make sure a station exists and serves the given lines; return its number."""
        if name not in self.graph.station_to_number:
            self.graph.add_station(name, self._next_number(), [])
        merged = list(self.graph.station_lines.get(name, []))
        for line in lines:
            if line and line not in merged:
                merged.append(line)
        self.graph.set_station_lines(name, merged)
        return self.graph.station_to_number[name]

    # --------------------------------------------------------------- queries
    def station_names(self) -> List[str]:
        """Return all station names, sorted."""
        return sorted(self.graph.station_to_number.keys())

    def line_names(self) -> List[str]:
        """Return all line names known to the network, sorted."""
        lines = set()
        for served in self.graph.station_lines.values():
            lines.update(served)
        for edge in self.graph.edges():
            lines.add(edge.line)
        return sorted(lines)

    def standardize(self, raw_name: Optional[str]) -> Optional[str]:
        """Map a user-entered station name to the official name, or None if unknown."""
        if raw_name is None:
            return None
        cleaned = " ".join(str(raw_name).split())
        if not cleaned:
            return None
        if cleaned in self.graph.station_to_number:
            return cleaned
        key = _normalize(cleaned)
        for name in self.station_names():
            if _normalize(name) == key:
                return name
        return None

    def suggest(self, raw_name: str, limit: int = 3) -> List[str]:
        """Return up to `limit` official station names similar to the input."""
        cleaned = " ".join(str(raw_name).split())
        return difflib.get_close_matches(cleaned, self.station_names(), n=limit, cutoff=0.6)

    def resolve_line(self, text: str) -> Optional[str]:
        """Map a user-entered line name to the official line name, or None."""
        key = _normalize(text)
        for line in self.line_names():
            if _normalize(line) == key:
                return line
        return None

    def number_of(self, name: str) -> int:
        """Return the station number of a (standardised or lenient) station name.

        Raises:
            StationNotFoundError: If the station does not exist.
        """
        canonical = self.standardize(name)
        if canonical is None:
            raise StationNotFoundError(f"Station '{name}' does not exist")
        return self.graph.station_to_number[canonical]

    def name_of(self, number: int) -> str:
        """Return the station name for a station number."""
        return self.graph.number_to_station.get(number, str(number))

    # --------------------------------------------------------------- updates
    def add_line(self, line_name: str, stations: Sequence[str], distances: Sequence[int]) -> None:
        """Add a new line through an ordered list of stations.

        Args:
            line_name: Name of the new line (must not exist yet).
            stations: Ordered station names along the line (new names are created).
            distances: Distance in meters between consecutive stations.

        Raises:
            ValueError: If the input is inconsistent.
        """
        line_name = " ".join(str(line_name).split())
        if not line_name:
            raise ValueError("Line name must not be empty")
        if line_name in self.line_names():
            raise ValueError(f"Line '{line_name}' already exists")
        names = [" ".join(str(s).split()) for s in stations]
        if len(names) < 2:
            raise ValueError("A line needs at least two stations")
        if len(set(names)) != len(names):
            raise ValueError("A line cannot visit the same station twice")
        if len(distances) != len(names) - 1:
            raise ValueError("Exactly one distance per consecutive station pair is required")
        for d in distances:
            if isinstance(d, bool) or not isinstance(d, (int, float)) or d <= 0:
                raise ValueError("Distances must be positive numbers (meters)")
        numbers = [self._ensure_station(name, [line_name]) for name in names]
        for i, distance in enumerate(distances):
            self.graph.add_edge(Edge(numbers[i], numbers[i + 1], distance, line_name))

    def modify_station(self, name: str, new_name: Optional[str] = None,
                       lines: Optional[Sequence[str]] = None) -> str:
        """Rename a station and/or replace its served lines.

        Returns:
            The (possibly new) official name of the station.

        Raises:
            StationNotFoundError: If the station does not exist.
            ValueError: If the new name is already used.
        """
        canonical = self.standardize(name)
        if canonical is None:
            raise StationNotFoundError(f"Station '{name}' does not exist")
        if new_name is not None:
            target = " ".join(str(new_name).split())
            if target and target != canonical:
                if target in self.graph.station_to_number:
                    raise ValueError(f"Station '{target}' already exists")
                self.graph.rename_station(canonical, target)
                canonical = target
        if lines is not None:
            cleaned = [str(x).strip() for x in lines if str(x).strip()]
            self.graph.set_station_lines(canonical, cleaned)
        return canonical

    def update_distance(self, name_a: str, name_b: str, distance: int,
                        line: Optional[str] = None) -> int:
        """Update the distance between two adjacent stations.

        Returns:
            Number of connections updated.

        Raises:
            StationNotFoundError: If a station does not exist.
            ValueError: If no connection exists or the distance is invalid.
        """
        a = self.standardize(name_a)
        b = self.standardize(name_b)
        if a is None:
            raise StationNotFoundError(f"Station '{name_a}' does not exist")
        if b is None:
            raise StationNotFoundError(f"Station '{name_b}' does not exist")
        updated = self.graph.update_edge_distance(
            self.graph.station_to_number[a], self.graph.station_to_number[b], distance, line)
        if updated == 0:
            raise ValueError(f"No connection between '{a}' and '{b}'")
        return updated
