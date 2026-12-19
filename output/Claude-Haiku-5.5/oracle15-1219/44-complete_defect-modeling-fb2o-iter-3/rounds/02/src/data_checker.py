"""Data integrity checks for the Beijing Subway network.

Checks performed:
  * coverage: required main lines exist and every line/station is populated,
  * connections: endpoints exist, lines are consistent with station data,
    no duplicate connections, and the network is fully connected,
  * distances: each connection distance lies within a plausible range.
"""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
from typing import List, Optional, Sequence

from models import SubwayNetwork

REQUIRED_LINES = (
    "Line 1", "Line 2", "Line 4", "Line 5", "Line 6", "Line 8", "Line 10",
    "Line 13", "Line 14", "Line 15", "Changping Line", "Yizhuang Line",
    "Fangshan Line", "Airport Line",
)
MIN_PLAUSIBLE_DISTANCE_M = 50.0
MAX_PLAUSIBLE_DISTANCE_M = 10_000.0


@dataclass
class IntegrityReport:
    """Outcome of a data integrity check."""

    coverage_ok: bool = True
    connection_ok: bool = True
    distance_ok: bool = True
    messages: List[str] = field(default_factory=list)

    @property
    def all_ok(self) -> bool:
        """True if all checks passed."""
        return self.coverage_ok and self.connection_ok and self.distance_ok

    def format(self) -> str:
        """Render the report as human-readable text."""
        lines = [
            "Data integrity check",
            f"  Coverage:    {'OK' if self.coverage_ok else 'FAILED'}",
            f"  Connections: {'OK' if self.connection_ok else 'FAILED'}",
            f"  Distances:   {'OK' if self.distance_ok else 'FAILED'}",
        ]
        if self.messages:
            lines.append("Details:")
            lines.extend(f"  - {message}" for message in self.messages)
        else:
            lines.append("No issues found.")
        lines.append(f"Overall: {'PASSED' if self.all_ok else 'FAILED'}")
        return "\n".join(lines)


class DataIntegrityChecker:
    """Runs integrity checks on a ``SubwayNetwork``."""

    def __init__(self, network: SubwayNetwork, required_lines: Sequence[str] = REQUIRED_LINES,
                 min_distance: float = MIN_PLAUSIBLE_DISTANCE_M,
                 max_distance: float = MAX_PLAUSIBLE_DISTANCE_M) -> None:
        self.network = network
        self.required_lines = tuple(required_lines)
        self.min_distance = min_distance
        self.max_distance = max_distance

    def run(self) -> IntegrityReport:
        """Execute all checks and return the combined report."""
        report = IntegrityReport()
        report.coverage_ok = self.check_coverage(report)
        report.connection_ok = self.check_connections(report)
        report.distance_ok = self.check_distances(report)
        return report

    def check_coverage(self, report: IntegrityReport) -> bool:
        """Verify that main lines are present and all lines have stations."""
        ok = True
        present = set(self.network.line_names())
        for line in self.required_lines:
            if line not in present:
                report.messages.append(f"missing main line: {line}")
                ok = False
        for line in self.network.line_names():
            if not self.network.stations_on_line(line):
                report.messages.append(f"line has no stations: {line}")
                ok = False
        for name in self.network.station_names():
            if not self.network.station_lines(name):
                report.messages.append(f"station has no lines: {name}")
                ok = False
        if not self.network.station_names():
            report.messages.append("network contains no stations")
            ok = False
        return ok

    def check_connections(self, report: IntegrityReport) -> bool:
        """Verify endpoints, line consistency, duplicates and connectivity."""
        ok = True
        seen = set()
        for conn in self.network.connections:
            key = (frozenset((conn.source, conn.dest)), conn.line)
            if key in seen:
                report.messages.append(
                    f"duplicate connection {conn.source} - {conn.dest} on {conn.line}")
                ok = False
            seen.add(key)
            for name in (conn.source, conn.dest):
                if not self.network.has_station(name):
                    report.messages.append(f"connection references unknown station: {name}")
                    ok = False
                elif conn.line not in self.network.station_lines(name):
                    report.messages.append(
                        f"station {name} is not listed on line {conn.line} of its connection")
                    ok = False

        if not self._is_connected():
            report.messages.append("network is not fully connected")
            ok = False
        return ok

    def check_distances(self, report: IntegrityReport) -> bool:
        """Verify that every connection distance is within the plausible range."""
        ok = True
        for conn in self.network.connections:
            if not (self.min_distance <= conn.distance <= self.max_distance):
                report.messages.append(
                    f"implausible distance {conn.distance} m between {conn.source} and {conn.dest}")
                ok = False
        return ok

    def _is_connected(self) -> bool:
        """Return True if all stations are reachable from one another."""
        graph = self.network.graph
        vertices = graph.vertices()
        if not vertices:
            return True
        start = vertices[0]
        visited = {start}
        queue = deque([start])
        while queue:
            current = queue.popleft()
            for edge in graph.adj(current):
                if edge.dest not in visited:
                    visited.add(edge.dest)
                    queue.append(edge.dest)
        return len(visited) == len(vertices)
