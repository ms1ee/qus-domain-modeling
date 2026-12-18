"""Data integrity checks for the subway dataset (triggered by --check_data)."""
from __future__ import annotations

from collections import deque

from models import SubwayNetwork

REQUIRED_LINES = [
    "Line 1", "Line 2", "Line 4", "Line 5", "Line 6", "Line 8", "Line 10",
    "Line 13", "Line 14", "Line 15", "Changping Line", "Yizhuang Line",
    "Fangshan Line", "Airport Line",
]
MAX_SEGMENT_DISTANCE_M = 10000
MAX_REPORTED_ITEMS = 10


class DataIntegrityChecker:
    """Validates station coverage, connection integrity, and distances.

    Attributes:
        passed: True if no issues were found by the last ``run``.
        issues: List of human-readable issue descriptions.
    """

    def __init__(self, network: SubwayNetwork, required_lines: list[str] | None = None):
        self.network = network
        self.required_lines = list(required_lines) if required_lines else list(REQUIRED_LINES)
        self.passed = False
        self.issues: list[str] = []

    def run(self) -> bool:
        """Execute all checks and return True if the dataset passes."""
        self.issues = []
        self._check_build_issues()
        self._check_station_coverage()
        self._check_connections()
        self._check_distances()
        self._check_connectivity()
        self.passed = not self.issues
        return self.passed

    def report(self) -> str:
        """Return a printable summary of the last run."""
        lines = ["Data integrity check: " + ("PASSED" if self.passed else "FAILED")]
        if self.passed:
            lines.append("No issues found.")
        else:
            lines.append(f"{len(self.issues)} issue(s) found:")
            lines.extend(f"  - {issue}" for issue in self.issues)
        return "\n".join(lines)

    def _check_build_issues(self) -> None:
        for issue in self.network.build_issues:
            self.issues.append(f"build: {issue}")

    def _check_station_coverage(self) -> None:
        if not self.network.stations:
            self.issues.append("coverage: no stations in the dataset")
            return
        served = {}
        for station in self.network.stations.values():
            for line in station.lines:
                served[line] = served.get(line, 0) + 1
        for line in self.required_lines:
            count = served.get(line, 0)
            if count == 0:
                self.issues.append(f"coverage: main line '{line}' has no stations")
            elif count < 2:
                self.issues.append(f"coverage: main line '{line}' has fewer than 2 stations")
        for station in self.network.stations.values():
            if not station.lines:
                self.issues.append(f"coverage: station '{station.name}' serves no line")

    def _check_connections(self) -> None:
        seen = set()
        for conn in self.network.raw_data.get("connections", []):
            src = conn.get("source")
            dst = conn.get("dest")
            line = conn.get("line")
            if src not in self.network.stations or dst not in self.network.stations:
                self.issues.append(f"connection: {src} - {dst} references unknown station")
                continue
            if line not in self.network.lines_of(src) or line not in self.network.lines_of(dst):
                self.issues.append(
                    f"connection: {src} - {dst} on '{line}' but a endpoint does not serve that line")
            key = (frozenset((src, dst)), line)
            if key in seen:
                self.issues.append(f"connection: duplicate connection {src} - {dst} on '{line}'")
            seen.add(key)

    def _check_distances(self) -> None:
        for conn in self.network.raw_data.get("connections", []):
            try:
                distance = int(conn.get("distance"))
            except (TypeError, ValueError):
                self.issues.append(
                    f"distance: connection {conn.get('source')} - {conn.get('dest')} "
                    "has a non-numeric distance")
                continue
            if distance <= 0:
                self.issues.append(
                    f"distance: connection {conn.get('source')} - {conn.get('dest')} "
                    f"has non-positive distance {distance}")
            elif distance > MAX_SEGMENT_DISTANCE_M:
                self.issues.append(
                    f"distance: connection {conn.get('source')} - {conn.get('dest')} "
                    f"distance {distance} m exceeds {MAX_SEGMENT_DISTANCE_M} m")

    def _check_connectivity(self) -> None:
        graph = self.network.graph
        nodes = graph.nodes()
        if not nodes:
            return
        visited = {nodes[0]}
        queue = deque([nodes[0]])
        while queue:
            v = queue.popleft()
            for edge in graph.adjacent(v):
                w = edge.other(v)
                if w not in visited:
                    visited.add(w)
                    queue.append(w)
        unreachable = [self.network.name_of(n) for n in nodes if n not in visited]
        if unreachable:
            shown = ", ".join(unreachable[:MAX_REPORTED_ITEMS])
            self.issues.append(
                f"connectivity: {len(unreachable)} station(s) not connected to the network: {shown}")
