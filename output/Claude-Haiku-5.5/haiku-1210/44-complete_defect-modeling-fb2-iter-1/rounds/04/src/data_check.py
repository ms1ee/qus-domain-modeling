"""Data integrity checks for the subway network (``--check_data``)."""

from collections import deque
from dataclasses import dataclass, field
from datetime import datetime


# Main lines that must be represented in the dataset (PRD section 4.1).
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

# Plausible range for a direct distance between neighbouring stations (meters).
MIN_PLAUSIBLE_DISTANCE_M = 50
MAX_PLAUSIBLE_DISTANCE_M = 10000


@dataclass
class DataCheckResult:
    """Outcome of a data integrity check."""

    passed: bool
    issues: list = field(default_factory=list)
    checked_at: str = ""


def check_network(network):
    """Run all integrity checks on a SubwayNetwork and return a DataCheckResult."""
    issues = []
    _check_coverage(network, issues)
    _check_connections(network, issues)
    _check_distances(network, issues)
    _check_connectivity(network, issues)
    return DataCheckResult(
        passed=not issues,
        issues=issues,
        checked_at=datetime.now().isoformat(timespec="seconds"),
    )


def _check_coverage(network, issues):
    """Verify that the main lines exist and that every station has a line."""
    known = {name.casefold(): name for name in network.line_names()}
    for required in REQUIRED_MAIN_LINES:
        key = required.casefold()
        if key not in known:
            issues.append(f"Main line '{required}' is missing from the network data")
            continue
        if len(network.lines[known[key]]) < 2:
            issues.append(f"Main line '{required}' has fewer than two stations")
    for name in network.station_names():
        if not network.get_station_lines(name):
            issues.append(f"Station '{name}' is not assigned to any line")


def _check_connections(network, issues):
    """Verify that connection endpoints exist, lie on the stated line and are not duplicated."""
    seen = set()
    degree = {name: 0 for name in network.station_names()}
    for conn in network.connections:
        source, dest, line = conn["source"], conn["dest"], conn["line"]
        for name in (source, dest):
            if not network.has_station(name):
                issues.append(f"Connection on '{line}' references unknown station '{name}'")
                continue
            if line not in network.get_station_lines(name):
                issues.append(f"Station '{name}' is not registered on line '{line}'")
        if source == dest:
            issues.append(f"Connection on '{line}' joins station '{source}' to itself")
            continue
        if source in degree:
            degree[source] += 1
        if dest in degree:
            degree[dest] += 1
        key = (frozenset((source, dest)), line)
        if key in seen:
            issues.append(f"Duplicate connection '{source}' - '{dest}' on '{line}'")
        seen.add(key)
    for name, count in degree.items():
        if count == 0:
            issues.append(f"Station '{name}' has no connections")


def _check_distances(network, issues):
    """Verify that every distance is numeric and within a plausible range."""
    for conn in network.connections:
        distance = conn["distance"]
        label = f"'{conn['source']}' - '{conn['dest']}' on '{conn['line']}'"
        if isinstance(distance, bool) or not isinstance(distance, (int, float)):
            issues.append(f"Distance for {label} is not a number")
            continue
        if not (MIN_PLAUSIBLE_DISTANCE_M <= distance <= MAX_PLAUSIBLE_DISTANCE_M):
            issues.append(
                f"Distance for {label} ({distance} m) is outside the plausible range "
                f"{MIN_PLAUSIBLE_DISTANCE_M}-{MAX_PLAUSIBLE_DISTANCE_M} m"
            )


def _check_connectivity(network, issues):
    """Verify that all stations are reachable from each other."""
    graph = network.graph
    vertices = graph.vertices()
    if not vertices:
        issues.append("Network contains no stations")
        return
    visited = {vertices[0]}
    queue = deque([vertices[0]])
    while queue:
        u = queue.popleft()
        for edge in graph.adj(u):
            if edge.dest not in visited:
                visited.add(edge.dest)
                queue.append(edge.dest)
    unreachable = [network.station_name(v) for v in vertices if v not in visited]
    for name in unreachable:
        issues.append(f"Station '{name}' is not connected to the main network")
