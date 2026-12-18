"""Data integrity checks and data update operations for the subway network."""

from __future__ import annotations

import re
from collections import deque
from dataclasses import dataclass, field

from data_loader import DATA_FILE_PATH, save_subway_data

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

MIN_PLAUSIBLE_DISTANCE_M = 100
MAX_PLAUSIBLE_DISTANCE_M = 10000

_LINE_KEYWORDS = {
    "changping": "changping",
    "昌平": "changping",
    "yizhuang": "yizhuang",
    "亦庄": "yizhuang",
    "fangshan": "fangshan",
    "房山": "fangshan",
    "airport": "airport",
    "机场": "airport",
}


def _line_key(name):
    """Map a line name (English or Chinese, e.g. 'Line 1' / '1号线') to a canonical key."""
    text = name.strip().lower()
    for keyword, key in _LINE_KEYWORDS.items():
        if keyword in text:
            return key
    match = re.search(r"(\d+)", text)
    if match:
        return f"line:{int(match.group(1))}"
    return text


@dataclass
class IntegrityReport:
    """Result of a data integrity check."""

    errors: list = field(default_factory=list)
    warnings: list = field(default_factory=list)

    @property
    def is_ok(self):
        return not self.errors

    def render(self):
        lines = ["Data integrity check report", "-" * 40]
        if not self.errors and not self.warnings:
            lines.append("No problems found.")
        for error in self.errors:
            lines.append(f"[ERROR]   {error}")
        for warning in self.warnings:
            lines.append(f"[WARNING] {warning}")
        lines.append("-" * 40)
        lines.append(f"Result: {'PASSED' if self.is_ok else 'FAILED'}")
        return "\n".join(lines)


class DataIntegrityChecker:
    """Runs coverage, connection and distance checks on a SubwayNetwork."""

    def __init__(self, network):
        self.network = network

    def run(self):
        report = IntegrityReport()
        self.check_station_coverage(report)
        self.check_connections(report)
        self.check_distances(report)
        return report

    def check_station_coverage(self, report):
        if not self.network.station_names():
            report.errors.append("No stations found in the network data")
            return
        covered = {_line_key(line) for line in self.network.all_lines()}
        for line in REQUIRED_MAIN_LINES:
            if _line_key(line) not in covered:
                report.errors.append(f"Main line '{line}' is not covered by the data")

    def check_connections(self, report):
        network = self.network
        graph = network.graph
        for name in network.station_names():
            if not graph.adj(network.number_of(name)):
                report.warnings.append(f"Station '{name}' has no connections")
        for edge in graph.edges():
            a = network.name_of(edge.source)
            b = network.name_of(edge.dest)
            for name in (a, b):
                if edge.line not in network.lines_of(name):
                    report.warnings.append(
                        f"Connection {a}-{b} is on line '{edge.line}' but station "
                        f"'{name}' does not list that line"
                    )
        vertices = graph.vertices()
        if vertices:
            seen = {vertices[0]}
            queue = deque([vertices[0]])
            while queue:
                v = queue.popleft()
                for edge in graph.adj(v):
                    w = edge.other(v)
                    if w not in seen:
                        seen.add(w)
                        queue.append(w)
            for v in vertices:
                if v not in seen:
                    report.errors.append(
                        f"Station '{network.name_of(v)}' is not connected to the network"
                    )

    def check_distances(self, report):
        network = self.network
        for edge in network.graph.edges():
            a = network.name_of(edge.source)
            b = network.name_of(edge.dest)
            if edge.distance <= 0:
                report.errors.append(f"Connection {a}-{b} has non-positive distance")
            elif not (MIN_PLAUSIBLE_DISTANCE_M <= edge.distance <= MAX_PLAUSIBLE_DISTANCE_M):
                report.warnings.append(
                    f"Connection {a}-{b} distance {edge.distance} m is outside the "
                    f"plausible range {MIN_PLAUSIBLE_DISTANCE_M}-{MAX_PLAUSIBLE_DISTANCE_M} m"
                )


class DataManager:
    """Provides data update operations and persistence for a SubwayNetwork."""

    def __init__(self, network, path=DATA_FILE_PATH):
        self.network = network
        self.path = path

    def add_line(self, line, stations, distances):
        """Add a new line given its ordered stations and consecutive distances (meters)."""
        self.network.add_line(line, stations, distances)

    def modify_station(self, name, lines=None, new_name=None):
        """Change a station's lines and/or rename it."""
        if lines is not None:
            self.network.set_station_lines(name, lines)
        if new_name is not None and new_name != name:
            self.network.rename_station(name, new_name)

    def update_distance(self, a, b, distance):
        """Update the distance between two directly connected stations."""
        self.network.update_distance(a, b, distance)

    def save(self, path=None):
        """Persist the current network to a JSON data file."""
        save_subway_data(self.network.to_dict(), path or self.path)
