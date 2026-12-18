"""Data integrity checks for the subway network (triggered by ``--check_data``)."""

import re
from collections import deque

from models import normalize_name

# Main lines that must be represented in the dataset (PRD section 4.1).
REQUIRED_LINES = [
    "Line 1", "Line 2", "Line 4", "Line 5", "Line 6", "Line 8", "Line 10",
    "Line 13", "Line 14", "Line 15", "Changping Line", "Yizhuang Line",
    "Fangshan Line", "Airport Line",
]

# Reasonable upper bound for the distance between two adjacent stations (meters).
MAX_REASONABLE_DISTANCE_METERS = 20000


def _line_matches(required, actual):
    """Return True if an actual dataset line name denotes the required line.

    Besides exact (normalised) equality, numbered lines such as "Line 1" also match
    names like "1号线" or "Line 1 (Batong)" that contain the same number.
    """
    if normalize_name(required) == normalize_name(actual):
        return True
    match = re.match(r"^line\s*(\d+)$", required.strip().lower())
    if match:
        number = match.group(1)
        has_number = re.search(rf"(?<!\d){number}(?!\d)", actual) is not None
        is_line = "号线" in actual or "line" in actual.lower()
        return has_number and is_line
    return False


class DataIntegrityChecker:
    """Checks coverage, connection integrity and distance accuracy of a ``SubwayNetwork``.

    Attributes:
        coverage_ok: Result of the station/line coverage check.
        connections_ok: Result of the connection integrity check.
        distances_ok: Result of the distance accuracy check.
        messages: Human-readable descriptions of the problems found.
    """

    def __init__(self):
        self.coverage_ok = True
        self.connections_ok = True
        self.distances_ok = True
        self.messages = []

    @property
    def all_ok(self):
        """True if all checks passed."""
        return self.coverage_ok and self.connections_ok and self.distances_ok

    def run(self, network):
        """Run all checks on the network and return True if everything passed."""
        self.messages = []
        self.coverage_ok = self._check_coverage(network)
        self.connections_ok = self._check_connections(network)
        self.distances_ok = self._check_distances(network)
        return self.all_ok

    def _check_coverage(self, network):
        ok = True
        for required in REQUIRED_LINES:
            if not any(_line_matches(required, actual) for actual in network.lines):
                self.messages.append(f"[coverage] main line '{required}' is missing from the data")
                ok = False
        for name, line in network.lines.items():
            if len(line.station_sequence) < 2:
                self.messages.append(f"[coverage] line '{name}' has fewer than two stations")
                ok = False
        if not network.stations:
            self.messages.append("[coverage] the network contains no stations")
            ok = False
        return ok

    def _check_connections(self, network):
        ok = True
        graph = network.graph
        nodes = graph.nodes()
        for number in nodes:
            if not graph.neighbors(number):
                self.messages.append(f"[connections] station '{network.name_of(number)}' has no connections")
                ok = False
            for edge in graph.neighbors(number):
                if edge.source == edge.dest:
                    self.messages.append(f"[connections] self-loop at '{network.name_of(number)}'")
                    ok = False
                    break
        if nodes:
            visited = {nodes[0]}
            queue = deque([nodes[0]])
            while queue:
                current = queue.popleft()
                for edge in graph.neighbors(current):
                    if edge.dest not in visited:
                        visited.add(edge.dest)
                        queue.append(edge.dest)
            unreachable = len(nodes) - len(visited)
            if unreachable:
                self.messages.append(f"[connections] {unreachable} station(s) are not connected to the network")
                ok = False
        return ok

    def _check_distances(self, network):
        ok = True
        for number in network.graph.nodes():
            for edge in network.graph.neighbors(number):
                if not (0 < edge.distance <= MAX_REASONABLE_DISTANCE_METERS):
                    self.messages.append(
                        f"[distances] distance {edge.distance} m between "
                        f"'{network.name_of(edge.source)}' and '{network.name_of(edge.dest)}' "
                        f"on '{edge.line}' is out of range"
                    )
                    ok = False
        return ok

    def format_report(self):
        """Return a printable summary of the integrity check."""
        def status(flag):
            return "OK" if flag else "FAILED"

        lines = [
            "Data integrity check",
            f"  Station coverage of main lines : {status(self.coverage_ok)}",
            f"  Connection integrity           : {status(self.connections_ok)}",
            f"  Distance accuracy              : {status(self.distances_ok)}",
        ]
        if self.messages:
            lines.append("Issues:")
            lines.extend(f"  - {message}" for message in self.messages)
        else:
            lines.append("No issues found.")
        return "\n".join(lines)
