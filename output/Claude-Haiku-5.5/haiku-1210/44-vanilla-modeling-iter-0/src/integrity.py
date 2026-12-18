"""Data integrity checks for the subway network (triggered by --check_data)."""
from __future__ import annotations

from collections import defaultdict
from typing import Dict, List, Set

from data_manager import DataManager
from models import IntegrityCheckResult

# Main lines that must be represented in the data set.
MAIN_LINES = (
    "Line 1", "Line 2", "Line 4", "Line 5", "Line 6", "Line 8", "Line 10",
    "Line 13", "Line 14", "Line 15", "Changping Line", "Yizhuang Line",
    "Fangshan Line", "Airport Line",
)

MIN_PLAUSIBLE_DISTANCE = 50      # meters
MAX_PLAUSIBLE_DISTANCE = 5000    # meters


def _check_station_coverage(manager: DataManager) -> List[str]:
    """Verify that each main line has stations and that no station is isolated."""
    issues: List[str] = []
    graph = manager.graph
    for line in MAIN_LINES:
        served = [name for name, lines in graph.station_lines.items() if line in lines]
        if not served:
            issues.append(f"Coverage: main line '{line}' has no stations in the network")
        elif len(served) < 2:
            issues.append(f"Coverage: main line '{line}' has fewer than two stations")
    for name, number in graph.station_to_number.items():
        if not graph.adjacent(number):
            issues.append(f"Connectivity: station '{name}' has no connections")
    return issues


def _check_connections(manager: DataManager, edges: list) -> List[str]:
    """Verify endpoints exist, lines are served by both endpoints, and no duplicates."""
    issues: List[str] = []
    graph = manager.graph
    seen: Dict[tuple, int] = defaultdict(int)
    for edge in edges:
        src = graph.number_to_station.get(edge.source)
        dst = graph.number_to_station.get(edge.dest)
        if src is None or dst is None:
            issues.append(f"Connection: edge {edge.source}-{edge.dest} references an unknown station")
            continue
        if edge.line not in graph.station_lines.get(src, []):
            issues.append(f"Connection: '{src}' does not list line '{edge.line}'")
        if edge.line not in graph.station_lines.get(dst, []):
            issues.append(f"Connection: '{dst}' does not list line '{edge.line}'")
        key = (min(src, dst), max(src, dst), edge.line)
        seen[key] += 1
    for (a, b, line), count in seen.items():
        if count > 1:
            issues.append(f"Connection: duplicate link {a} - {b} on '{line}' ({count} times)")
    return issues


def _check_line_connectivity(manager: DataManager, edges: list) -> List[str]:
    """Verify that the stations of each line form a single connected piece."""
    issues: List[str] = []
    for line in manager.line_names():
        adjacency: Dict[int, Set[int]] = defaultdict(set)
        for edge in edges:
            if edge.line == line:
                adjacency[edge.source].add(edge.dest)
                adjacency[edge.dest].add(edge.source)
        if not adjacency:
            continue
        seen: Set[int] = set()
        components = 0
        for start in adjacency:
            if start in seen:
                continue
            components += 1
            stack = [start]
            seen.add(start)
            while stack:
                node = stack.pop()
                for nxt in adjacency[node]:
                    if nxt not in seen:
                        seen.add(nxt)
                        stack.append(nxt)
        if components > 1:
            issues.append(f"Connectivity: line '{line}' is split into {components} disconnected pieces")
    return issues


def _check_distances(manager: DataManager, edges: list) -> List[str]:
    """Verify that every distance is a positive number within a plausible range."""
    issues: List[str] = []
    graph = manager.graph
    for edge in edges:
        src = graph.number_to_station.get(edge.source, str(edge.source))
        dst = graph.number_to_station.get(edge.dest, str(edge.dest))
        if not isinstance(edge.distance, (int, float)) or edge.distance <= 0:
            issues.append(f"Distance: '{src}' - '{dst}' has an invalid distance {edge.distance}")
        elif not (MIN_PLAUSIBLE_DISTANCE <= edge.distance <= MAX_PLAUSIBLE_DISTANCE):
            issues.append(
                f"Distance: '{src}' - '{dst}' ({edge.line}) distance {edge.distance} m is outside "
                f"the plausible range {MIN_PLAUSIBLE_DISTANCE}-{MAX_PLAUSIBLE_DISTANCE} m")
    return issues


def run_integrity_check(manager: DataManager) -> IntegrityCheckResult:
    """Run all data integrity checks and return the aggregated result."""
    edges = list(manager.graph.edges())
    issues: List[str] = []
    issues.extend(_check_station_coverage(manager))
    issues.extend(_check_connections(manager, edges))
    issues.extend(_check_line_connectivity(manager, edges))
    issues.extend(_check_distances(manager, edges))
    issues.extend(f"Load: {warning}" for warning in manager.load_warnings)
    return IntegrityCheckResult(passed=not issues, issues=issues)
