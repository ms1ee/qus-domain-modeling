"""Data integrity checks, station name resolution and network data updates."""

from __future__ import annotations

import difflib
import re
from dataclasses import dataclass, field
from typing import List, Tuple

from models import Edge, Graph, StationNotFoundError, SubwayError

# Main lines that must be represented in the network.
REQUIRED_MAIN_LINES = [
    "Line 1", "Line 2", "Line 4", "Line 5", "Line 6", "Line 8", "Line 10",
    "Line 13", "Line 14", "Line 15", "Changping Line", "Yizhuang Line",
    "Fangshan Line", "Airport Line",
]

# Distance accuracy thresholds (meters).
MIN_PLAUSIBLE_DISTANCE_M = 50
MAX_PLAUSIBLE_DISTANCE_M = 5000

# Minimum similarity for a non-exact station name to be matched to the nearest station.
NEAREST_MATCH_CUTOFF = 0.4


@dataclass
class IntegrityReport:
    """Result of a data integrity check."""

    is_valid: bool
    errors: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)


def check_integrity(graph: Graph) -> IntegrityReport:
    """Run coverage, connection and distance checks on the network graph."""
    errors: List[str] = []
    warnings: List[str] = []

    if graph.station_count == 0:
        errors.append("network contains no stations")

    # Station data coverage.
    for name in graph.stations():
        if not graph.lines_of(name):
            errors.append(f"station '{name}' has no line affiliation")
    present_lines = set(graph.lines())
    for line in REQUIRED_MAIN_LINES:
        if line not in present_lines:
            warnings.append(f"main line '{line}' is not represented in the dataset")

    # Connection integrity and distance accuracy.
    distances: dict = {}
    connected = set()
    for edge in graph.all_edges():
        distances[(edge.source, edge.dest, edge.line)] = edge.distance
        connected.add(edge.source)
        connected.add(edge.dest)

    for edge in graph.all_edges():
        src = graph.name_of(edge.source)
        dst = graph.name_of(edge.dest)
        label = f"{src} -> {dst} ({edge.line})"
        if edge.distance <= 0:
            errors.append(f"non-positive distance on {label}")
        elif edge.distance < MIN_PLAUSIBLE_DISTANCE_M or edge.distance > MAX_PLAUSIBLE_DISTANCE_M:
            warnings.append(f"distance {edge.distance} m on {label} looks implausible")
        if edge.line not in graph.lines_of(src) or edge.line not in graph.lines_of(dst):
            errors.append(f"line of {label} is not served by both endpoints")
        reverse_key = (edge.dest, edge.source, edge.line)
        if reverse_key not in distances:
            warnings.append(f"one-way connection without reverse direction: {label}")
        elif distances[reverse_key] != edge.distance:
            warnings.append(
                f"distance mismatch between directions of {src} and {dst} on {edge.line}"
            )

    for name, number in graph.station_to_number.items():
        if number not in connected:
            errors.append(f"station '{name}' is isolated (no connections)")

    return IntegrityReport(is_valid=not errors, errors=errors, warnings=warnings)


def _normalize(name: str) -> str:
    """Normalise a name for comparison: remove whitespace and ignore case."""
    return re.sub(r"\s+", "", name).casefold()


def resolve_station(graph: Graph, raw: str, label: str = "Station") -> Tuple[str, bool]:
    """Map user input to an official station name.

    Returns:
        (official_name, exact_match). When the input is not an exact (normalised)
        match, the nearest station name is returned with exact_match=False.

    Raises:
        StationNotFoundError: if no station is reasonably close to the input.
    """
    if raw is None or not raw.strip():
        raise StationNotFoundError(f"{label} is empty, please enter a station name")

    index = {}
    for name in graph.stations():
        index.setdefault(_normalize(name), name)

    key = _normalize(raw)
    if key in index:
        return index[key], True
    if key.endswith("站") and key[:-1] in index:
        return index[key[:-1]], True

    matches = difflib.get_close_matches(key, list(index), n=1, cutoff=NEAREST_MATCH_CUTOFF)
    if matches:
        return index[matches[0]], False
    raise StationNotFoundError(f"{label} '{raw.strip()}' does not exist, please check the station name")


class NetworkUpdater:
    """Applies maintenance updates (new lines, station edits, distance changes) to a graph."""

    def __init__(self, graph: Graph) -> None:
        self.graph = graph

    def add_line(
        self,
        line_name: str,
        station_names: List[str],
        distances_meters: List[int],
        bidirectional: bool = True,
    ) -> None:
        """Add a new line through an ordered list of stations.

        Args:
            line_name: name of the new line (must not already exist).
            station_names: ordered station names; unknown names are created.
            distances_meters: distance between consecutive stations (len - 1 values).
            bidirectional: also add the reverse direction of every connection.
        """
        line_name = line_name.strip()
        if not line_name:
            raise SubwayError("line name must not be empty")
        if line_name in self.graph.lines():
            raise SubwayError(f"line '{line_name}' already exists")
        names = [name.strip() for name in station_names]
        if len(names) < 2:
            raise SubwayError("a line needs at least two stations")
        if len(set(names)) != len(names):
            raise SubwayError("a line cannot contain duplicate stations")
        if len(distances_meters) != len(names) - 1:
            raise SubwayError("expected one distance per pair of consecutive stations")

        for name in names:
            if not self.graph.has_station(name):
                self.graph.add_station(name, self.graph.next_number())
            self.graph.add_station_line(name, line_name)

        for index, distance in enumerate(distances_meters):
            if distance <= 0:
                raise SubwayError("distances must be positive")
            a = self.graph.number_of(names[index])
            b = self.graph.number_of(names[index + 1])
            self.graph.add_edge(Edge(a, b, distance, line_name))
            if bidirectional:
                self.graph.add_edge(Edge(b, a, distance, line_name))

    def modify_station(self, old_name: str, new_name: str = None, lines: List[str] = None) -> None:
        """Rename a station and/or replace its list of lines."""
        if not self.graph.has_station(old_name):
            raise StationNotFoundError(f"station '{old_name}' does not exist")
        target = old_name
        if new_name and new_name.strip() and new_name.strip() != old_name:
            target = new_name.strip()
            self.graph.rename_station(old_name, target)
        if lines is not None:
            self.graph.set_station_lines(target, lines)

    def update_distance(self, name_a: str, name_b: str, distance_meters: int, bidirectional: bool = True) -> int:
        """Update the distance of the direct connection between two stations.

        Returns:
            Number of edges updated.
        """
        if distance_meters <= 0:
            raise SubwayError("distance must be positive")
        a = self.graph.number_of(name_a)
        b = self.graph.number_of(name_b)
        edges = [e for e in self.graph.get_edges(a) if e.dest == b]
        if bidirectional:
            edges += [e for e in self.graph.get_edges(b) if e.dest == a]
        if not edges:
            raise SubwayError(f"no direct connection between '{name_a}' and '{name_b}'")
        for edge in edges:
            edge.distance = distance_meters
        return len(edges)
