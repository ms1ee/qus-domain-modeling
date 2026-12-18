"""Data integrity checks for the subway network (triggered by --check_data)."""

import math
from typing import List

from network import SubwayNetwork

# Main lines that must be present with at least two stations each.
REQUIRED_LINES = [
    "Line 1", "Line 2", "Line 4", "Line 5", "Line 6", "Line 8", "Line 10",
    "Line 13", "Line 14", "Line 15", "Changping Line", "Yizhuang Line",
    "Fangshan Line", "Airport Line",
]
# Plausible range for distances between adjacent stations, in meters.
MIN_REASONABLE_DISTANCE_M = 20.0
MAX_REASONABLE_DISTANCE_M = 10000.0


class DataIntegrityChecker:
    """Runs coverage, connection and distance checks on a SubwayNetwork.

    Attributes:
        last_check_passed: result of the most recent run.
        error_messages: list of problems found by the most recent run.
    """

    def __init__(self) -> None:
        self.last_check_passed = False
        self.error_messages: List[str] = []

    def run(self, network: SubwayNetwork) -> bool:
        """Execute all checks and return True if no problems were found."""
        self.error_messages = []
        self._check_station_coverage(network)
        self._check_connections(network)
        self._check_distances(network)
        self.last_check_passed = not self.error_messages
        return self.last_check_passed

    def report(self) -> str:
        """Return a human-readable summary of the last run."""
        if self.last_check_passed:
            return "Data integrity check PASSED: no problems found."
        lines = [f"Data integrity check FAILED with {len(self.error_messages)} problem(s):"]
        lines.extend(f"  - {msg}" for msg in self.error_messages)
        return "\n".join(lines)

    def _check_station_coverage(self, network: SubwayNetwork) -> None:
        for line in REQUIRED_LINES:
            if line not in network.lines:
                self.error_messages.append(f"Main line '{line}' is missing from the data")
            elif len(network.lines[line].station_sequence) < 2:
                self.error_messages.append(f"Main line '{line}' has fewer than 2 stations")
        if set(network.station_to_number) != set(network.graph.station_lines):
            self.error_messages.append("Station registry and graph station lines are inconsistent")
        for name, number in network.station_to_number.items():
            if not network.graph.has_node(number):
                self.error_messages.append(f"Station '{name}' is not a node of the graph")
            if not network.graph.station_lines.get(name):
                self.error_messages.append(f"Station '{name}' has no line affiliation")

    def _check_connections(self, network: SubwayNetwork) -> None:
        for edge in network.graph.all_edges():
            names = (self._name_of(network, edge.source), self._name_of(network, edge.dest))
            for name in names:
                if name is None:
                    self.error_messages.append(f"Connection endpoint {edge.source}/{edge.dest} is unknown")
                elif edge.line not in network.graph.station_lines.get(name, []):
                    self.error_messages.append(
                        f"Connection on '{edge.line}' touches '{name}', which does not serve that line")
            reverse_exists = any(
                e.line == edge.line for e in network.graph.edges_between(edge.dest, edge.source))
            if not reverse_exists:
                self.error_messages.append(
                    f"Connection {edge.source}-{edge.dest} on '{edge.line}' is not bidirectional")
        for name, number in network.station_to_number.items():
            if not network.graph.neighbors(number):
                self.error_messages.append(f"Station '{name}' has no connections")

    def _check_distances(self, network: SubwayNetwork) -> None:
        for edge in network.graph.all_edges():
            d = edge.distance
            if not math.isfinite(d):
                self.error_messages.append(f"Distance {edge.source}-{edge.dest} is not finite")
            elif not (MIN_REASONABLE_DISTANCE_M <= d <= MAX_REASONABLE_DISTANCE_M):
                self.error_messages.append(
                    f"Distance {d:.0f} m between {self._name_of(network, edge.source)} and "
                    f"{self._name_of(network, edge.dest)} on '{edge.line}' is outside the "
                    f"plausible range {MIN_REASONABLE_DISTANCE_M:.0f}-{MAX_REASONABLE_DISTANCE_M:.0f} m")

    @staticmethod
    def _name_of(network: SubwayNetwork, number: int):
        station = network.number_to_station.get(number)
        return station.name if station else None
