"""Data integrity checks for the subway dataset (``--check_data``)."""

from collections import deque
from dataclasses import dataclass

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

MIN_SEGMENT_DISTANCE_M = 200
MAX_SEGMENT_DISTANCE_M = 5000


@dataclass(frozen=True)
class DataCheckResult:
    """Outcome of a data integrity check."""

    passed: bool
    message: str


def run_data_check(data):
    """Run coverage, connection-integrity and distance-accuracy checks.

    Args:
        data: The raw dataset dictionary.

    Returns:
        DataCheckResult: ``passed`` is False if any error was found; warnings
        do not fail the check.
    """
    errors = []
    warnings = []
    stations = [s for s in data.get("stations", []) if isinstance(s, dict)]
    connections = [c for c in data.get("connections", []) if isinstance(c, dict)]

    # --- station data ------------------------------------------------------
    station_lines = {}
    for entry in stations:
        name = entry.get("name")
        if not isinstance(name, str) or not name.strip():
            errors.append("A station entry has an empty or invalid name")
            continue
        if name in station_lines:
            warnings.append(f"Duplicate station entry '{name}'")
            station_lines[name].update(entry.get("lines", []))
        else:
            station_lines[name] = set(entry.get("lines", []))

    lines_in_data = set()
    for lines in station_lines.values():
        lines_in_data.update(lines)
    for conn in connections:
        if isinstance(conn.get("line"), str):
            lines_in_data.add(conn["line"])

    for line in MAIN_LINES:
        served = sum(1 for lines in station_lines.values() if line in lines)
        if served == 0:
            errors.append(f"Main line '{line}' has no stations in the dataset")
        elif served < 2:
            errors.append(f"Main line '{line}' has fewer than two stations")

    # --- connection integrity ---------------------------------------------
    adjacency = {name: set() for name in station_lines}
    seen_pairs = set()
    for idx, conn in enumerate(connections):
        label = f"connection #{idx}"
        src, dst = conn.get("source"), conn.get("dest")
        line, distance = conn.get("line"), conn.get("distance")
        if not all(k in conn for k in ("source", "dest", "distance", "line")):
            errors.append(f"{label} is missing required fields")
            continue
        if src not in station_lines or dst not in station_lines:
            errors.append(f"{label} references an unknown station ({src} -> {dst})")
            continue
        label = f"{src} -> {dst} ({line})"
        if src == dst:
            errors.append(f"{label} is a self-loop")
            continue
        if line not in station_lines[src] or line not in station_lines[dst]:
            errors.append(f"{label}: line is not served by both endpoints")
        if isinstance(distance, bool) or not isinstance(distance, (int, float)) or distance <= 0:
            errors.append(f"{label}: distance must be a positive number")
            continue
        if not (MIN_SEGMENT_DISTANCE_M <= distance <= MAX_SEGMENT_DISTANCE_M):
            warnings.append(f"{label}: distance {distance} m is outside the expected range")
        key = (frozenset((src, dst)), line)
        if key in seen_pairs:
            warnings.append(f"{label}: duplicate connection")
        seen_pairs.add(key)
        adjacency[src].add(dst)
        adjacency[dst].add(src)

    # --- connectivity -------------------------------------------------------
    if station_lines:
        isolated = [name for name, nbrs in adjacency.items() if not nbrs]
        for name in isolated:
            errors.append(f"Station '{name}' has no connections")
        start = next(iter(station_lines))
        reached = _bfs(adjacency, start)
        unreachable = [n for n in station_lines if n not in reached]
        if unreachable:
            errors.append(f"{len(unreachable)} station(s) are not connected to the network")

    passed = not errors
    summary = (
        f"{len(station_lines)} stations, {len(connections)} connections, "
        f"{len(lines_in_data)} lines"
    )
    lines_out = []
    if passed:
        lines_out.append(f"Data check passed: {summary}")
    else:
        lines_out.append(f"Data check failed: {summary}")
    for msg in errors:
        lines_out.append(f"  ERROR: {msg}")
    for msg in warnings:
        lines_out.append(f"  WARNING: {msg}")
    return DataCheckResult(passed, "\n".join(lines_out))


def _bfs(adjacency, start):
    """Return the set of stations reachable from ``start``."""
    visited = {start}
    queue = deque([start])
    while queue:
        node = queue.popleft()
        for nbr in adjacency.get(node, ()):
            if nbr not in visited:
                visited.add(nbr)
                queue.append(nbr)
    return visited
