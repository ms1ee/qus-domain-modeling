"""Data integrity checks for the subway network.

Three families of checks are performed:
  * coverage: expected main lines and representative stations are present;
  * connections: stations are connected, every station has at least one edge,
    and connection records reference known stations without duplicates;
  * distances: every track distance lies in a plausible range and is integral.
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
from typing import Any, Dict, List, Mapping, Optional, Set, Tuple

from models import Graph

# Main lines that must be present in the dataset (from the PRD).
EXPECTED_LINES: Tuple[str, ...] = (
    "Line 1", "Line 2", "Line 4", "Line 5", "Line 6", "Line 8", "Line 10",
    "Line 13", "Line 14", "Line 15", "Changping Line", "Yizhuang Line",
    "Fangshan Line", "Airport Line",
)

# Representative stations of some main lines (missing ones produce warnings).
REPRESENTATIVE_STATIONS: Dict[str, Tuple[str, ...]] = {
    "Line 1": ("Pingguoyuan", "Sihui East"),
    "Line 2": ("Xizhimen", "Dongzhimen"),
    "Line 5": ("Songjiazhuang",),
}

MIN_DISTANCE_METERS: float = 100.0
MAX_DISTANCE_METERS: float = 10000.0


@dataclass
class IntegrityReport:
    """Result of a full integrity check run."""

    coverage_check_passed: bool
    connection_check_passed: bool
    distance_check_passed: bool
    errors: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)

    @property
    def passed(self) -> bool:
        """True if all three checks passed."""
        return (self.coverage_check_passed and self.connection_check_passed
                and self.distance_check_passed)

    def render(self) -> str:
        """Return a human-readable summary of the check results."""
        def status(flag: bool) -> str:
            return "PASS" if flag else "FAIL"

        lines = [
            "Data integrity check",
            f"  Coverage:    {status(self.coverage_check_passed)}",
            f"  Connections: {status(self.connection_check_passed)}",
            f"  Distances:   {status(self.distance_check_passed)}",
        ]
        if self.errors:
            lines.append("Errors:")
            lines.extend(f"  - {message}" for message in self.errors)
        if self.warnings:
            lines.append("Warnings:")
            lines.extend(f"  - {message}" for message in self.warnings)
        lines.append("Overall: " + ("PASS" if self.passed else "FAIL"))
        return "\n".join(lines)


class DataIntegrityChecker:
    """Runs integrity checks on a built graph and optionally the raw dataset.

    Attributes:
        coverage_check_passed: Result of the last coverage check.
        connection_check_passed: Result of the last connection check.
        distance_check_passed: Result of the last distance check.
    """

    def __init__(self, graph: Graph, raw_data: Optional[Mapping[str, Any]] = None) -> None:
        self.graph: Graph = graph
        self.raw_data: Optional[Mapping[str, Any]] = raw_data
        self.coverage_check_passed: bool = False
        self.connection_check_passed: bool = False
        self.distance_check_passed: bool = False
        self._errors: List[str] = []
        self._warnings: List[str] = []

    # ------------------------------------------------------------------
    # Individual checks
    # ------------------------------------------------------------------
    def check_coverage(self) -> bool:
        """Verify that expected main lines and representative stations exist."""
        present_lines: Set[str] = {edge.line for edge in self.graph.iter_edges()}
        if self.graph.vertex_count == 0:
            self._errors.append("Coverage: the network contains no stations")
        missing_lines = [line for line in EXPECTED_LINES if line not in present_lines]
        for line in missing_lines:
            self._errors.append(f"Coverage: expected line '{line}' is missing")
        for line, stations in REPRESENTATIVE_STATIONS.items():
            for station in stations:
                if not self.graph.has_station(station):
                    self._warnings.append(
                        f"Coverage: representative station '{station}' of {line} not found")
        self.coverage_check_passed = not missing_lines and self.graph.vertex_count > 0
        return self.coverage_check_passed

    def check_connections(self) -> bool:
        """Verify station connectivity and the consistency of connection records."""
        errors_before = len(self._errors)
        numbers = list(self.graph.number_to_station)
        if not numbers:
            self._errors.append("Connections: no stations available")
        else:
            for number in numbers:
                if not self.graph.neighbors(number):
                    self._errors.append(
                        f"Connections: station '{self.graph.name_of(number)}' has no connections")
            seen = {numbers[0]}
            queue = deque([numbers[0]])
            while queue:
                vertex = queue.popleft()
                for edge in self.graph.neighbors(vertex):
                    nxt = edge.other(vertex)
                    if nxt not in seen:
                        seen.add(nxt)
                        queue.append(nxt)
            unreachable = [self.graph.name_of(n) for n in numbers if n not in seen]
            if unreachable:
                self._errors.append(
                    "Connections: network is not connected; unreachable stations: "
                    + ", ".join(sorted(unreachable)[:20]))

        if self.raw_data is not None:
            self._check_raw_connections()

        self.connection_check_passed = len(self._errors) == errors_before
        return self.connection_check_passed

    def _check_raw_connections(self) -> None:
        """Validate connection records of the raw dataset."""
        listed = {entry.get("name") for entry in self.raw_data.get("stations", [])
                  if isinstance(entry, dict)}
        seen_pairs: Set[Tuple[str, str, str]] = set()
        for conn in self.raw_data.get("connections", []):
            if not isinstance(conn, dict):
                self._errors.append(f"Connections: malformed record {conn!r}")
                continue
            src, dst, line = conn.get("source"), conn.get("dest"), conn.get("line")
            if not src or not dst or not line:
                self._errors.append(f"Connections: incomplete record {conn!r}")
                continue
            if src == dst:
                self._errors.append(f"Connections: self-loop at '{src}'")
            for name in (src, dst):
                if name not in listed:
                    self._warnings.append(
                        f"Connections: station '{name}' is referenced but not listed in stations")
            key = (min(src, dst), max(src, dst), line)
            if key in seen_pairs:
                self._warnings.append(
                    f"Connections: duplicate connection {src} - {dst} on {line}")
            seen_pairs.add(key)

    def check_distances(self) -> bool:
        """Verify that every distance is within the plausible range and integral."""
        errors_before = len(self._errors)
        for edge in self.graph.iter_edges():
            if not (MIN_DISTANCE_METERS <= edge.distance <= MAX_DISTANCE_METERS):
                self._errors.append(
                    f"Distances: {self.graph.name_of(edge.source)} - "
                    f"{self.graph.name_of(edge.dest)} ({edge.line}) has distance "
                    f"{edge.distance} m outside [{MIN_DISTANCE_METERS:.0f}, "
                    f"{MAX_DISTANCE_METERS:.0f}]")
        if self.raw_data is not None:
            for conn in self.raw_data.get("connections", []):
                if not isinstance(conn, dict):
                    continue
                value = conn.get("distance")
                if isinstance(value, bool) or not isinstance(value, (int, float)):
                    self._errors.append(f"Distances: non-numeric distance {value!r}")
                elif isinstance(value, float) and not value.is_integer():
                    self._warnings.append(f"Distances: non-integer distance {value} m")
        self.distance_check_passed = len(self._errors) == errors_before
        return self.distance_check_passed

    # ------------------------------------------------------------------
    # Aggregate run
    # ------------------------------------------------------------------
    def run_all(self) -> IntegrityReport:
        """Run all checks and return a consolidated report."""
        self._errors = []
        self._warnings = []
        self.check_coverage()
        self.check_connections()
        self.check_distances()
        return IntegrityReport(
            coverage_check_passed=self.coverage_check_passed,
            connection_check_passed=self.connection_check_passed,
            distance_check_passed=self.distance_check_passed,
            errors=list(self._errors),
            warnings=list(self._warnings),
        )
