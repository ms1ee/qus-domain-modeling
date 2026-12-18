"""Data integrity checks for the subway network dataset."""

from collections import deque
from typing import Dict, List, Set, Tuple

from data_manager import DataManager

# Representative lines that must be present in the dataset (errors if missing).
REPRESENTATIVE_LINES: List[str] = [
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
]

# Representative stations expected on some main lines (warnings if missing).
REPRESENTATIVE_STATIONS: Dict[str, List[str]] = {
    "Line 1": ["Pingguoyuan", "Tiananmen East"],
    "Line 2": ["Xizhimen", "Dongzhimen"],
    "Line 10": ["Yonghegong Lama Temple"],
}

MIN_PLAUSIBLE_DISTANCE_M: float = 50.0
MAX_PLAUSIBLE_DISTANCE_M: float = 5000.0


class DataIntegrityChecker:
    """Runs coverage, connection, distance and connectivity checks.

    Attributes:
        lastCheckPassed: Result of the most recent ``run`` call.
    """

    def __init__(self, data_manager: DataManager) -> None:
        self.dataManager = data_manager
        self.lastCheckPassed: bool = False
        self.errors: List[str] = []
        self.warnings: List[str] = []

    def run(self) -> bool:
        """Execute all checks. Returns True when no errors were found."""
        self.errors = []
        self.warnings = []
        self._check_load_problems()
        self._check_line_coverage()
        self._check_station_coverage()
        self._check_connections()
        self._check_distances()
        self._check_connectivity()
        self.lastCheckPassed = not self.errors
        return self.lastCheckPassed

    def report(self) -> str:
        """Return a human-readable summary of the last check."""
        dm = self.dataManager
        status = "PASSED" if self.lastCheckPassed else "FAILED"
        out = [
            f"Data integrity check: {status}",
            (
                f"Stations: {len(dm.station_to_number)}, Lines: {len(dm.lines)}, "
                f"Connections: {dm.graph.edge_count}"
            ),
        ]
        if self.errors:
            out.append("Errors:")
            out.extend(f"  - {msg}" for msg in self.errors)
        if self.warnings:
            out.append("Warnings:")
            out.extend(f"  - {msg}" for msg in self.warnings)
        if not self.errors and not self.warnings:
            out.append("No problems found.")
        return "\n".join(out)

    # -- individual checks ---------------------------------------------------

    def _check_load_problems(self) -> None:
        """Report problems detected while loading the dataset."""
        self.errors.extend(self.dataManager.load_errors)
        self.warnings.extend(self.dataManager.load_warnings)

    def _check_line_coverage(self) -> None:
        """Verify that representative main lines exist and have stations."""
        dm = self.dataManager
        for line in REPRESENTATIVE_LINES:
            if line not in dm.lines:
                self.errors.append(f"Representative line '{line}' is missing")
            elif len(dm.get_line_stations(line)) < 2:
                self.errors.append(f"Line '{line}' has fewer than two stations")

    def _check_station_coverage(self) -> None:
        """Verify that representative stations are included in the system."""
        dm = self.dataManager
        for line, stations in REPRESENTATIVE_STATIONS.items():
            for station in stations:
                if not dm.has_station(station):
                    self.warnings.append(
                        f"Representative station '{station}' of {line} is not in the data"
                    )

    def _check_connections(self) -> None:
        """Check connection endpoints, line membership, and duplicates."""
        dm = self.dataManager
        seen: Set[Tuple[int, int, str]] = set()
        for edge in dm.iter_edges():
            src = dm.get_station_name(edge.source)
            dst = dm.get_station_name(edge.dest)
            key = (min(edge.source, edge.dest), max(edge.source, edge.dest), edge.line)
            if key in seen:
                self.warnings.append(f"Duplicate connection {src} - {dst} on {edge.line}")
            seen.add(key)
            if edge.line not in dm.get_station_lines(src) or edge.line not in dm.get_station_lines(dst):
                self.warnings.append(
                    f"Connection {src} - {dst} on {edge.line}: a station does not list this line"
                )

    def _check_distances(self) -> None:
        """Check that distances are positive and within a plausible range."""
        dm = self.dataManager
        for edge in dm.iter_edges():
            src = dm.get_station_name(edge.source)
            dst = dm.get_station_name(edge.dest)
            if edge.distance <= 0:
                self.errors.append(f"Connection {src} - {dst} has non-positive distance")
            elif not (MIN_PLAUSIBLE_DISTANCE_M <= edge.distance <= MAX_PLAUSIBLE_DISTANCE_M):
                self.warnings.append(
                    f"Connection {src} - {dst} distance {edge.distance:.0f} m is outside "
                    f"the plausible range {MIN_PLAUSIBLE_DISTANCE_M:.0f}-{MAX_PLAUSIBLE_DISTANCE_M:.0f} m"
                )

    def _check_connectivity(self) -> None:
        """Check that the whole network and each line are connected."""
        dm = self.dataManager
        nodes = dm.graph.nodes()
        if not nodes:
            self.errors.append("The network contains no stations")
            return

        reached = self._bfs(nodes[0], None)
        unreachable = [dm.get_station_name(n) for n in nodes if n not in reached]
        if unreachable:
            self.warnings.append(
                f"{len(unreachable)} station(s) are not connected to the main network, "
                f"e.g. {', '.join(unreachable[:5])}"
            )

        for line in dm.line_names():
            ids = [dm.station_to_number[s] for s in dm.get_line_stations(line)
                   if s in dm.station_to_number]
            if len(ids) < 2:
                continue
            reached_line = self._bfs(ids[0], line)
            missing = [dm.get_station_name(n) for n in ids if n not in reached_line]
            if missing:
                self.warnings.append(
                    f"Line '{line}' is not fully connected; unreached stations: "
                    f"{', '.join(missing[:5])}"
                )

    def _bfs(self, start: int, line):
        """Breadth-first search from ``start``; optionally restricted to one line."""
        graph = self.dataManager.graph
        visited = {start}
        queue = deque([start])
        while queue:
            node = queue.popleft()
            for edge in graph.neighbors(node):
                if line is not None and edge.line != line:
                    continue
                if edge.dest not in visited:
                    visited.add(edge.dest)
                    queue.append(edge.dest)
        return visited
