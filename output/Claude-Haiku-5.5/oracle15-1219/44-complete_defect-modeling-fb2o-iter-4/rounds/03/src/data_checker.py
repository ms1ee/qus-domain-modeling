"""Data integrity checks for the Beijing Subway network data.

Three categories are checked:
  * coverage     : required main lines exist and are represented by stations
  * connectivity : connections reference known stations, lines are served by
                   their endpoints and the network is a single connected graph
  * distance     : distances are positive, plausible and consistent
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
from typing import Dict, List, Set

from data_loader import build_graph
from models import clean_name, normalize_line

REQUIRED_LINES = [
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

MAX_SEGMENT_DISTANCE_M = 10000.0   # a single inter-station distance above this is suspicious
MIN_STATIONS_PER_LINE = 2


@dataclass
class IntegrityReport:
    """Outcome of a data integrity check."""

    coverage_valid: bool = True
    connectivity_valid: bool = True
    distance_valid: bool = True
    messages: List[str] = field(default_factory=list)

    @property
    def is_valid(self) -> bool:
        return self.coverage_valid and self.connectivity_valid and self.distance_valid

    def format(self) -> str:
        """Return a printable summary of the check."""
        def status(flag: bool) -> str:
            return "PASS" if flag else "FAIL"

        lines = [
            "Data integrity check",
            f"  Coverage    : {status(self.coverage_valid)}",
            f"  Connectivity: {status(self.connectivity_valid)}",
            f"  Distance    : {status(self.distance_valid)}",
        ]
        if self.messages:
            lines.append("Details:")
            lines.extend(f"  - {message}" for message in self.messages)
        else:
            lines.append("No issues found.")
        lines.append(f"Overall: {'PASS' if self.is_valid else 'FAIL'}")
        return "\n".join(lines)


def check_data(data: dict) -> IntegrityReport:
    """Run all integrity checks on loaded subway data and return a report."""
    report = IntegrityReport()
    stations = data.get("stations") if isinstance(data, dict) else None
    connections = data.get("connections") if isinstance(data, dict) else None
    if not isinstance(stations, list) or not isinstance(connections, list):
        report.coverage_valid = False
        report.messages.append("data must contain 'stations' and 'connections' lists")
        return report

    # ---- Coverage -------------------------------------------------------
    station_lines: Dict[str, Set[str]] = {}
    for item in stations:
        name = clean_name(item.get("name"))
        if not name:
            report.coverage_valid = False
            report.messages.append("station entry without a name")
            continue
        if name in station_lines:
            report.connectivity_valid = False
            report.messages.append(f"duplicate station entry '{name}'")
        station_lines.setdefault(name, set()).update(
            normalize_line(line) for line in item.get("lines", []) if clean_name(line)
        )

    if not station_lines:
        report.coverage_valid = False
        report.messages.append("no stations found")

    stations_per_line: Dict[str, int] = {}
    for lines in station_lines.values():
        for line in lines:
            stations_per_line[line] = stations_per_line.get(line, 0) + 1

    for required in REQUIRED_LINES:
        key = normalize_line(required)
        count = stations_per_line.get(key, 0)
        if count == 0:
            report.coverage_valid = False
            report.messages.append(f"required line '{required}' is not covered")
        elif count < MIN_STATIONS_PER_LINE:
            report.coverage_valid = False
            report.messages.append(
                f"line '{required}' covers only {count} station(s)"
            )

    # ---- Connectivity ---------------------------------------------------
    seen_pairs: Dict[frozenset, float] = {}
    for conn in connections:
        src = clean_name(conn.get("source"))
        dst = clean_name(conn.get("dest"))
        line = normalize_line(conn.get("line"))
        for end in (src, dst):
            if end not in station_lines:
                report.connectivity_valid = False
                report.messages.append(f"connection references unknown station '{end}'")
        for end in (src, dst):
            if end in station_lines and line and line not in station_lines[end]:
                report.connectivity_valid = False
                report.messages.append(
                    f"station '{end}' is not recorded as serving line '{conn.get('line')}'"
                )
        if src and src == dst:
            report.connectivity_valid = False
            report.messages.append(f"self-loop connection at '{src}'")

    if station_lines and connections:
        try:
            graph = build_graph(data)
        except (KeyError, TypeError, ValueError) as exc:
            report.connectivity_valid = False
            report.messages.append(f"network could not be built: {exc}")
        else:
            visited = {0}
            queue = deque([0])
            while queue:
                node = queue.popleft()
                for edge in graph.neighbors(node):
                    if edge.dest not in visited:
                        visited.add(edge.dest)
                        queue.append(edge.dest)
            unreachable = graph.station_count - len(visited)
            if unreachable > 0:
                report.connectivity_valid = False
                report.messages.append(
                    f"{unreachable} station(s) are not connected to the main network"
                )

    # ---- Distance -------------------------------------------------------
    for conn in connections:
        src = clean_name(conn.get("source"))
        dst = clean_name(conn.get("dest"))
        try:
            distance = float(conn.get("distance"))
        except (TypeError, ValueError):
            report.distance_valid = False
            report.messages.append(f"connection {src}-{dst} has a non-numeric distance")
            continue
        if distance <= 0 or distance > MAX_SEGMENT_DISTANCE_M:
            report.distance_valid = False
            report.messages.append(
                f"connection {src}-{dst} has an implausible distance {distance} m"
            )
        pair = frozenset((src, dst))
        if pair in seen_pairs and seen_pairs[pair] != distance:
            report.distance_valid = False
            report.messages.append(
                f"inconsistent distances recorded between {src} and {dst}"
            )
        seen_pairs.setdefault(pair, distance)

    return report
