"""Data integrity checks and data update helpers.

Operates on the raw dataset dictionary (as returned by ``load_subway_data``)
so that updates can be saved with ``save_subway_data``.
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
from typing import Any, Dict, Iterable, List, Optional

__all__ = [
    "REQUIRED_MAIN_LINES",
    "MIN_DISTANCE_M",
    "MAX_DISTANCE_M",
    "IntegrityReport",
    "check_data_integrity",
    "add_line",
    "update_station",
    "update_distance",
]

# Main lines whose presence is verified by the coverage check.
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

# Plausible range for a single inter-station distance (meters).
MIN_DISTANCE_M = 100
MAX_DISTANCE_M = 10_000


@dataclass
class IntegrityReport:
    """Result of an integrity check."""

    errors: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.errors


def _is_positive_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value > 0


def check_data_integrity(data: Dict[str, Any]) -> IntegrityReport:
    """Run station coverage, connection, distance and connectivity checks."""
    report = IntegrityReport()
    stations = data.get("stations")
    connections = data.get("connections")
    if not isinstance(stations, list) or not isinstance(connections, list):
        report.errors.append("dataset must contain 'stations' and 'connections' lists")
        return report

    # --- station data -----------------------------------------------------
    station_lines: Dict[str, List[str]] = {}
    for idx, st in enumerate(stations):
        if not isinstance(st, dict) or not isinstance(st.get("name"), str):
            report.errors.append(f"station #{idx} has no valid name")
            continue
        name = st["name"]
        lines = st.get("lines")
        if not isinstance(lines, list) or not lines:
            report.errors.append(f"station {name!r} has no line information")
            continue
        if name in station_lines:
            report.errors.append(f"duplicate station name {name!r}")
            continue
        station_lines[name] = list(lines)

    if len(station_lines) < 2:
        report.errors.append("network must contain at least two stations")

    # --- coverage of main lines ------------------------------------------
    covered = {line for lines in station_lines.values() for line in lines}
    for line in REQUIRED_MAIN_LINES:
        if line not in covered:
            report.warnings.append(f"main line {line!r} has no stations in the dataset")

    # --- connection integrity and distance accuracy -----------------------
    adjacency: Dict[str, set] = {name: set() for name in station_lines}
    seen = set()
    for idx, conn in enumerate(connections):
        if not isinstance(conn, dict) or not all(k in conn for k in ("source", "dest", "distance", "line")):
            report.errors.append(f"connection #{idx} is malformed")
            continue
        src, dst, dist, line = conn["source"], conn["dest"], conn["distance"], conn["line"]
        if src not in station_lines or dst not in station_lines:
            report.errors.append(f"connection #{idx} references unknown station: {src!r} -> {dst!r}")
            continue
        if src == dst:
            report.errors.append(f"connection #{idx} is a self loop at {src!r}")
            continue
        if not _is_positive_int(dist):
            report.errors.append(f"connection {src!r} -> {dst!r} has invalid distance {dist!r}")
        elif not MIN_DISTANCE_M <= dist <= MAX_DISTANCE_M:
            report.warnings.append(
                f"connection {src!r} -> {dst!r} distance {dist} m is outside "
                f"[{MIN_DISTANCE_M}, {MAX_DISTANCE_M}] m"
            )
        if line not in station_lines[src] or line not in station_lines[dst]:
            report.errors.append(f"line {line!r} is not served by both {src!r} and {dst!r}")
        key = (frozenset((src, dst)), line)
        if key in seen:
            report.errors.append(f"duplicate connection {src!r} <-> {dst!r} on {line!r}")
        seen.add(key)
        adjacency[src].add(dst)
        adjacency[dst].add(src)

    isolated = [name for name, nb in adjacency.items() if not nb]
    for name in isolated:
        report.warnings.append(f"station {name!r} has no connections")

    # --- connectivity -------------------------------------------------------
    if station_lines:
        unvisited = set(station_lines)
        components = 0
        while unvisited:
            components += 1
            start = unvisited.pop()
            queue = deque([start])
            while queue:
                cur = queue.popleft()
                for nxt in adjacency[cur]:
                    if nxt in unvisited:
                        unvisited.remove(nxt)
                        queue.append(nxt)
        if components > 1:
            report.errors.append(f"network is split into {components} disconnected components")

    return report


def add_line(
    data: Dict[str, Any],
    line_name: str,
    station_names: List[str],
    distances: List[int],
) -> None:
    """Add a new line with the given ordered stations and inter-station distances.

    New stations are created; existing stations gain the new line name.

    Raises:
        ValueError: On invalid input or if the line already has connections.
    """
    if len(station_names) < 2:
        raise ValueError("a line needs at least two stations")
    if len(distances) != len(station_names) - 1:
        raise ValueError("distances must have one entry per consecutive station pair")
    if any(not _is_positive_int(d) for d in distances):
        raise ValueError("distances must be positive integers (meters)")
    if any(c.get("line") == line_name for c in data.get("connections", [])):
        raise ValueError(f"line {line_name!r} already exists")

    by_name = {st["name"]: st for st in data.get("stations", [])}
    for name in station_names:
        if name in by_name:
            if line_name not in by_name[name]["lines"]:
                by_name[name]["lines"].append(line_name)
        else:
            st = {"name": name, "lines": [line_name]}
            data.setdefault("stations", []).append(st)
            by_name[name] = st

    for a, b, d in zip(station_names, station_names[1:], distances):
        data.setdefault("connections", []).append(
            {"source": a, "dest": b, "distance": int(d), "line": line_name}
        )


def update_station(
    data: Dict[str, Any],
    name: str,
    new_name: Optional[str] = None,
    lines: Optional[Iterable[str]] = None,
) -> None:
    """Modify a station's name and/or line affiliation.

    Raises:
        KeyError: If the station does not exist.
        ValueError: If the new name is already used by another station.
    """
    station = next((st for st in data.get("stations", []) if st["name"] == name), None)
    if station is None:
        raise KeyError(f"station {name!r} not found")
    if lines is not None:
        station["lines"] = list(lines)
    if new_name and new_name != name:
        if any(st["name"] == new_name for st in data["stations"]):
            raise ValueError(f"station {new_name!r} already exists")
        station["name"] = new_name
        for conn in data.get("connections", []):
            if conn["source"] == name:
                conn["source"] = new_name
            if conn["dest"] == name:
                conn["dest"] = new_name


def update_distance(
    data: Dict[str, Any],
    source: str,
    dest: str,
    distance: int,
    line: Optional[str] = None,
) -> int:
    """Update the distance between two adjacent stations (both directions).

    Returns:
        The number of connections updated.

    Raises:
        ValueError: If the distance is not a positive integer.
        KeyError: If no matching connection exists.
    """
    if not _is_positive_int(distance):
        raise ValueError("distance must be a positive integer (meters)")
    count = 0
    for conn in data.get("connections", []):
        same_pair = {conn["source"], conn["dest"]} == {source, dest}
        if same_pair and (line is None or conn["line"] == line):
            conn["distance"] = int(distance)
            count += 1
    if count == 0:
        raise KeyError(f"no connection between {source!r} and {dest!r}")
    return count
