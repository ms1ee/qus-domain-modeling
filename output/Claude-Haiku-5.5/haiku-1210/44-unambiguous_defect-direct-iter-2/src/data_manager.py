"""Data integrity checks for the subway network dataset."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
from typing import Dict, List, Set

from models import line_key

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

# Representative stations used for coverage checks (missing ones are warnings).
REPRESENTATIVE_STATIONS = {
    "Line 1": ("苹果园", "西单", "天安门东"),
    "Line 2": ("西直门", "建国门"),
    "Line 4": ("圆明园", "北京南站"),
    "Line 5": ("宋家庄", "北新桥"),
    "Line 6": ("北海北", "南锣鼓巷"),
    "Line 8": ("鼓楼大街", "什刹海"),
    "Line 10": ("芍药居", "国贸"),
    "Line 13": ("回龙观", "西直门"),
    "Line 14": ("大望路",),
    "Line 15": ("望京东",),
    "Changping Line": ("西二旗",),
    "Yizhuang Line": ("亦庄火车站",),
    "Fangshan Line": ("郭公庄",),
    "Airport Line": ("三元桥", "东直门"),
}

MIN_PLAUSIBLE_DISTANCE_M = 100
MAX_PLAUSIBLE_DISTANCE_M = 8000


@dataclass
class IntegrityReport:
    """Result of a data integrity check.

    Attributes:
        errors: Problems that make the data unusable for queries.
        warnings: Suspicious or incomplete data that should be reviewed.
        checked: Names of the checks that were executed.
    """

    errors: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    checked: List[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        """True if no errors were found."""
        return not self.errors


def _count_components(adjacency: Dict[str, Set[str]]) -> int:
    """Count connected components of an undirected adjacency mapping."""
    seen: Set[str] = set()
    count = 0
    for start in adjacency:
        if start in seen:
            continue
        count += 1
        seen.add(start)
        queue = deque([start])
        while queue:
            current = queue.popleft()
            for neighbour in adjacency[current]:
                if neighbour not in seen:
                    seen.add(neighbour)
                    queue.append(neighbour)
    return count


def _check_line_coverage(network, report: IntegrityReport) -> None:
    report.checked.append("station and line coverage")
    present = {line_key(rec["line"]) for rec in network.connections}
    for line in MAIN_LINES:
        if line_key(line) not in present:
            report.errors.append("main line '%s' has no connections in the dataset" % line)
    for line, stations in REPRESENTATIVE_STATIONS.items():
        for station in stations:
            if not network.has_station(station):
                report.warnings.append(
                    "representative station '%s' of %s is missing" % (station, line)
                )


def _check_connections(network, report: IntegrityReport) -> None:
    report.checked.append("connection integrity")
    report.checked.append("distance accuracy")
    seen: Dict[tuple, bool] = {}
    for rec in network.connections:
        source = rec["source"]
        dest = rec["dest"]
        line = rec["line"]
        distance = rec["distance"]
        label = "%s-%s (%s)" % (source, dest, line)
        if source == dest:
            report.errors.append("connection %s starts and ends at the same station" % label)
        if isinstance(distance, bool) or not isinstance(distance, int) or distance <= 0:
            report.errors.append("connection %s has invalid distance %r" % (label, distance))
        elif distance < MIN_PLAUSIBLE_DISTANCE_M or distance > MAX_PLAUSIBLE_DISTANCE_M:
            report.warnings.append(
                "connection %s has implausible distance %d m" % (label, distance)
            )
        for name in (source, dest):
            if not network.has_station(name):
                report.errors.append("connection %s references unknown station '%s'" % (label, name))
            elif line_key(line) not in {line_key(l) for l in network.lines_of(name)}:
                report.warnings.append("station '%s' is not listed as serving %s" % (name, line))
        key = (frozenset((source, dest)), line_key(line))
        if key in seen:
            report.warnings.append("duplicate connection %s" % label)
        seen[key] = True


def _check_stations(network, report: IntegrityReport) -> None:
    report.checked.append("station connectivity")
    for name in network.all_station_names():
        number = network.station_number(name)
        edges = network.graph.adj(number)
        if not edges:
            report.errors.append("station '%s' has no connections" % name)
            continue
        served = {line_key(edge.line) for edge in edges}
        for line in network.lines_of(name):
            if line_key(line) not in served:
                report.warnings.append(
                    "station '%s' lists line '%s' but has no connection on it" % (name, line)
                )


def _check_connectivity(network, report: IntegrityReport) -> None:
    report.checked.append("network and line connectivity")
    whole: Dict[str, Set[str]] = {}
    per_line: Dict[str, Dict[str, Set[str]]] = {}
    for rec in network.connections:
        source, dest, line = rec["source"], rec["dest"], rec["line"]
        whole.setdefault(source, set()).add(dest)
        whole.setdefault(dest, set()).add(source)
        bucket = per_line.setdefault(line_key(line), {})
        bucket.setdefault(source, set()).add(dest)
        bucket.setdefault(dest, set()).add(source)
    if whole:
        parts = _count_components(whole)
        if parts > 1:
            report.errors.append("network is disconnected into %d parts" % parts)
    for line in MAIN_LINES:
        bucket = per_line.get(line_key(line))
        if bucket:
            parts = _count_components(bucket)
            if parts > 1:
                report.warnings.append("line %s is split into %d segments in the data" % (line, parts))


def check_data_integrity(network) -> IntegrityReport:
    """Run all data integrity checks on a ``SubwayNetwork``.

    Checks performed:
        * coverage of main lines and representative stations
        * connection integrity (known stations, no self loops, no duplicates)
        * distance accuracy (positive integers within plausible bounds)
        * station and network connectivity

    Returns:
        An ``IntegrityReport`` with errors, warnings and executed checks.
    """
    report = IntegrityReport()
    _check_line_coverage(network, report)
    _check_connections(network, report)
    _check_stations(network, report)
    _check_connectivity(network, report)
    return report


def format_integrity_report(report: IntegrityReport) -> str:
    """Render an integrity report as console text."""
    out = ["Data integrity check", "Checks performed: " + ", ".join(report.checked)]
    if report.errors:
        out.append("Errors (%d):" % len(report.errors))
        out.extend("  [ERROR] %s" % message for message in report.errors)
    if report.warnings:
        out.append("Warnings (%d):" % len(report.warnings))
        out.extend("  [WARN] %s" % message for message in report.warnings)
    if not report.errors and not report.warnings:
        out.append("No problems found.")
    out.append("Result: %s" % ("PASSED" if report.ok else "FAILED"))
    return "\n".join(out)
