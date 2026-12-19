"""Data integrity checks for the subway network.

Checks performed:
    * coverage: main lines and representative stations are present
    * connectivity: every station is reachable and no duplicate connections exist
    * distance: every connection distance lies in a plausible range
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from typing import List

from models import normalize_line
from network import SubwayNetwork

MAIN_LINES = (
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

REPRESENTATIVE_STATIONS = ("西直门", "国贸", "东直门", "复兴门", "建国门")

MIN_PLAUSIBLE_DISTANCE_METERS: float = 50.0
MAX_PLAUSIBLE_DISTANCE_METERS: float = 10000.0


@dataclass
class IntegrityReport:
    """Outcome of all integrity checks."""

    coverage_passed: bool = False
    connectivity_passed: bool = False
    distance_passed: bool = False
    messages: List[str] = field(default_factory=list)

    @property
    def all_passed(self) -> bool:
        """True only if every category passed."""
        return self.coverage_passed and self.connectivity_passed and self.distance_passed


class DataIntegrityChecker:
    """Runs the data integrity checks against a ``SubwayNetwork``."""

    def __init__(self, network: SubwayNetwork) -> None:
        self.network = network
        self.messages: List[str] = []

    def check_coverage(self) -> bool:
        """Verify that main lines and representative stations are included."""
        passed = True
        known = {normalize_line(line) for line in self.network.all_lines()}
        missing_lines = [line for line in MAIN_LINES if line not in known]
        if missing_lines:
            passed = False
            self.messages.append("Coverage FAIL: missing main lines: " + ", ".join(missing_lines))
        else:
            self.messages.append("Coverage OK: all main lines are present")

        missing_stations = [
            station for station in REPRESENTATIVE_STATIONS
            if self.network.resolve_station(station) is None
        ]
        if missing_stations:
            passed = False
            self.messages.append(
                "Coverage FAIL: missing representative stations: " + ", ".join(missing_stations)
            )
        else:
            self.messages.append("Coverage OK: representative stations are present")
        self.messages.append(f"Stations: {len(self.network.station_names())}, lines: {len(known)}")
        return passed

    def check_connectivity(self) -> bool:
        """Verify station connectivity and absence of duplicate connections."""
        passed = True
        graph = self.network.graph
        nodes = graph.nodes()
        if not nodes:
            self.messages.append("Connectivity FAIL: network has no stations")
            return False

        isolated = [self.network.name_of(n) for n in nodes if not graph.adjacent(n)]
        if isolated:
            passed = False
            self.messages.append("Connectivity FAIL: isolated stations: " + ", ".join(isolated))

        seen = {nodes[0]}
        stack = [nodes[0]]
        while stack:
            current = stack.pop()
            for edge in graph.adjacent(current):
                nxt = edge.other(current)
                if nxt not in seen:
                    seen.add(nxt)
                    stack.append(nxt)
        unreachable = [self.network.name_of(n) for n in nodes if n not in seen]
        if unreachable:
            passed = False
            self.messages.append(
                "Connectivity FAIL: unreachable stations: " + ", ".join(unreachable[:10])
            )

        keys = Counter(
            (min(e.source, e.dest), max(e.source, e.dest), e.line) for e in graph.edges()
        )
        duplicates = [key for key, count in keys.items() if count > 1]
        if duplicates:
            passed = False
            self.messages.append(f"Connectivity FAIL: {len(duplicates)} duplicate connection(s)")

        if passed:
            self.messages.append(
                f"Connectivity OK: {len(nodes)} stations, {graph.edge_count} connections"
            )
        return passed

    def check_distances(self) -> bool:
        """Verify that every connection distance is within the plausible range."""
        bad = []
        for edge in self.network.graph.edges():
            if not (MIN_PLAUSIBLE_DISTANCE_METERS <= edge.weight <= MAX_PLAUSIBLE_DISTANCE_METERS):
                bad.append(
                    f"{self.network.name_of(edge.source)}-{self.network.name_of(edge.dest)} "
                    f"({edge.line}): {edge.weight} m"
                )
        if bad:
            self.messages.append(
                f"Distance FAIL: {len(bad)} implausible distance(s): " + "; ".join(bad[:10])
            )
            return False
        self.messages.append("Distance OK: all distances are within the plausible range")
        return True

    def run(self) -> IntegrityReport:
        """Run every check and return the combined report."""
        self.messages = []
        coverage = self.check_coverage()
        connectivity = self.check_connectivity()
        distance = self.check_distances()
        return IntegrityReport(
            coverage_passed=coverage,
            connectivity_passed=connectivity,
            distance_passed=distance,
            messages=list(self.messages),
        )
