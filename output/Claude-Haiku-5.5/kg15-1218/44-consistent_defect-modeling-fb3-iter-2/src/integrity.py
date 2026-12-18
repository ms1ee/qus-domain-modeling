"""Data integrity checks for the subway network (triggered by --check_data)."""
from __future__ import annotations

from dataclasses import dataclass, field

from network import SubwayNetwork

MAIN_LINES: tuple[str, ...] = (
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

MAX_PLAUSIBLE_DISTANCE_M = 10000.0


@dataclass
class IntegrityReport:
    """Result of the integrity check.

    Attributes:
        passed: True when no ERROR-level issue was found.
        issues: Human-readable issue messages prefixed with ERROR or WARNING.
    """

    passed: bool
    issues: list[str] = field(default_factory=list)


def _check_station_coverage(network: SubwayNetwork, issues: list[str]) -> None:
    """Verify that main lines are present and stations are well formed."""
    for line in MAIN_LINES:
        stations = network.lines.get(line, [])
        if not stations:
            issues.append(f"ERROR: main line '{line}' has no stations in the network")
        elif len(stations) < 2:
            issues.append(f"WARNING: main line '{line}' has only {len(stations)} station(s)")
    for name in network.undeclared_stations:
        issues.append(f"WARNING: station '{name}' is used by connections but not listed as a station")
    for name, lines in network.graph.station_lines.items():
        if not lines:
            issues.append(f"WARNING: station '{name}' is not served by any line")


def _check_connections(network: SubwayNetwork, issues: list[str]) -> None:
    """Verify connection endpoints, line membership and bidirectional consistency."""
    graph = network.graph
    for edge in graph.edges():
        source_name = network.number_to_station[edge.source]
        dest_name = network.number_to_station[edge.dest]
        if edge.source == edge.dest:
            issues.append(f"ERROR: self-loop connection at '{source_name}' on {edge.line}")
            continue
        if edge.line not in graph.station_lines.get(source_name, []):
            issues.append(f"WARNING: '{source_name}' is not listed as served by {edge.line}")
        if edge.line not in graph.station_lines.get(dest_name, []):
            issues.append(f"WARNING: '{dest_name}' is not listed as served by {edge.line}")
        reverse = [e for e in graph.find_edges(edge.dest, edge.source) if e.line == edge.line]
        if not reverse:
            issues.append(
                f"WARNING: one-way connection '{source_name}' -> '{dest_name}' on {edge.line}"
            )
        elif edge.source < edge.dest and reverse[0].distance != edge.distance:
            issues.append(
                f"WARNING: asymmetric distance between '{source_name}' and '{dest_name}' on {edge.line}"
            )


def _check_distances(network: SubwayNetwork, issues: list[str]) -> None:
    """Verify that every distance is positive and plausible."""
    for edge in network.graph.edges():
        source_name = network.number_to_station[edge.source]
        dest_name = network.number_to_station[edge.dest]
        if edge.distance <= 0:
            issues.append(f"ERROR: non-positive distance on '{source_name}' -> '{dest_name}'")
        elif edge.distance > MAX_PLAUSIBLE_DISTANCE_M:
            issues.append(
                f"WARNING: implausibly long distance ({edge.distance:.0f} m) on "
                f"'{source_name}' -> '{dest_name}'"
            )


def check_integrity(network: SubwayNetwork) -> IntegrityReport:
    """Run all integrity checks on a network and return the report."""
    issues: list[str] = []
    _check_station_coverage(network, issues)
    _check_connections(network, issues)
    _check_distances(network, issues)
    passed = not any(issue.startswith("ERROR") for issue in issues)
    return IntegrityReport(passed=passed, issues=issues)
