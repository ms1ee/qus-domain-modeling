"""Data integrity checks for the subway network (triggered by ``--check_data``).

Three families of checks are performed:
    * coverage     - required main lines exist and have a usable station sequence;
    * connectivity - connection endpoints are declared, lines match, graph is connected;
    * distances    - distances are numeric and within plausible inter-station bounds.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import List

from subway_network import SubwayNetwork, canonical_line_name

REQUIRED_MAIN_LINES = (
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

MIN_SEGMENT_DISTANCE_M = 50
MAX_SEGMENT_DISTANCE_M = 10000


@dataclass
class IntegrityReport:
    """Outcome of a data integrity check."""

    coverage_valid: bool = True
    connectivity_valid: bool = True
    distance_valid: bool = True
    messages: List[str] = field(default_factory=list)

    @property
    def is_valid(self) -> bool:
        """True when all check families passed."""
        return self.coverage_valid and self.connectivity_valid and self.distance_valid

    def to_text(self) -> str:
        """Render the report for the console."""

        def mark(ok: bool) -> str:
            return "OK" if ok else "FAILED"

        lines = [
            "Data integrity check",
            "--------------------",
            f"Coverage     : {mark(self.coverage_valid)}",
            f"Connectivity : {mark(self.connectivity_valid)}",
            f"Distances    : {mark(self.distance_valid)}",
            f"Overall      : {'PASSED' if self.is_valid else 'FAILED'}",
        ]
        if self.messages:
            lines.append("")
            lines.append("Details:")
            lines.extend(f"  - {message}" for message in self.messages)
        return "\n".join(lines)


class DataIntegrityChecker:
    """Runs coverage, connectivity and distance checks on a ``SubwayNetwork``."""

    def __init__(self, network: SubwayNetwork) -> None:
        self.network = network

    def run(self) -> IntegrityReport:
        """Execute all checks and return the combined report."""
        report = IntegrityReport()
        self._check_coverage(report)
        self._check_connectivity(report)
        self._check_distances(report)
        return report

    # ----- coverage ----------------------------------------------------------
    def _check_coverage(self, report: IntegrityReport) -> None:
        if self.network.station_count == 0:
            report.coverage_valid = False
            report.messages.append("Coverage: the network contains no stations")
            return

        present = {}
        for name in self.network.line_names():
            present.setdefault(canonical_line_name(name), []).append(name)

        for required in REQUIRED_MAIN_LINES:
            key = canonical_line_name(required)
            if key not in present:
                report.coverage_valid = False
                report.messages.append(f"Coverage: main line '{required}' is missing")
                continue
            stations = self.network.line_stations(present[key][0])
            if len(stations) < 2:
                report.coverage_valid = False
                report.messages.append(f"Coverage: main line '{required}' has fewer than two stations")

    # ----- connectivity ------------------------------------------------------
    def _check_connectivity(self, report: IntegrityReport) -> None:
        for name in self.network.undeclared_stations:
            report.connectivity_valid = False
            report.messages.append(f"Connectivity: station '{name}' is used by a connection but not declared")

        for conn in self.network.connections():
            for endpoint in (conn["source"], conn["dest"]):
                if conn["line"] not in self.network.declared_lines(endpoint):
                    report.connectivity_valid = False
                    report.messages.append(
                        f"Connectivity: station '{endpoint}' does not list line '{conn['line']}' "
                        f"used by its connection to '{conn['dest'] if endpoint == conn['source'] else conn['source']}'"
                    )

        graph = self.network.graph
        vertices = graph.vertices()
        if vertices:
            seen = {vertices[0]}
            stack = [vertices[0]]
            while stack:
                node = stack.pop()
                for edge in graph.adjacent(node):
                    nxt = edge.other(node)
                    if nxt not in seen:
                        seen.add(nxt)
                        stack.append(nxt)
            if len(seen) != len(vertices):
                unreachable = [self.network.name_of(v) for v in vertices if v not in seen]
                report.connectivity_valid = False
                report.messages.append(
                    f"Connectivity: {len(unreachable)} station(s) unreachable from "
                    f"'{self.network.name_of(vertices[0])}', e.g. {', '.join(unreachable[:5])}"
                )

    # ----- distances ---------------------------------------------------------
    def _check_distances(self, report: IntegrityReport) -> None:
        seen = {}
        for conn in self.network.connections():
            label = f"{conn['source']} - {conn['dest']} ({conn['line']})"
            distance = conn["distance"]
            if conn["source"] == conn["dest"]:
                report.distance_valid = False
                report.messages.append(f"Distance: connection {label} links a station to itself")
                continue
            if isinstance(distance, bool) or not isinstance(distance, (int, float)):
                report.distance_valid = False
                report.messages.append(f"Distance: connection {label} has a non-numeric distance")
                continue
            if distance < MIN_SEGMENT_DISTANCE_M or distance > MAX_SEGMENT_DISTANCE_M:
                report.distance_valid = False
                report.messages.append(
                    f"Distance: connection {label} has {distance} m, outside "
                    f"[{MIN_SEGMENT_DISTANCE_M}, {MAX_SEGMENT_DISTANCE_M}] m"
                )
            key = (frozenset((conn["source"], conn["dest"])), conn["line"])
            if key in seen:
                report.messages.append(f"Distance: duplicate connection {label} (warning)")
            seen[key] = True
