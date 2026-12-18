"""Data integrity checks for the subway network."""

import datetime
from dataclasses import dataclass, field

# Main lines that must be present in the dataset.
REQUIRED_MAIN_LINES = (
    "Line 1", "Line 2", "Line 4", "Line 5", "Line 6", "Line 8", "Line 10",
    "Line 13", "Line 14", "Line 15", "Changping Line", "Yizhuang Line",
    "Fangshan Line", "Airport Line",
)

# Representative stations expected on each main line (warnings only if absent).
REPRESENTATIVE_STATIONS = {
    "Line 1": "Pingguoyuan",
    "Line 2": "Xizhimen",
    "Line 4": "Beijing Zoo",
    "Line 5": "Songjiazhuang",
    "Line 8": "Olympic Forest Park",
    "Line 13": "Xi'erqi",
}

# Adjacent stations further apart than this are reported as suspicious.
MAX_PLAUSIBLE_SEGMENT_METERS = 10000


@dataclass
class IntegrityReport:
    """Result of a data integrity check."""

    passed: bool
    messages: list = field(default_factory=list)
    checked_at: datetime.datetime = field(default_factory=datetime.datetime.now)


def check_network(network):
    """Run coverage, connection and distance checks on a SubwayNetwork.

    Returns:
        IntegrityReport: passed is False if any error was found; warnings do not fail the check.
    """
    errors = []
    warnings = []

    # Station and line coverage.
    station_names = network.station_names()
    line_names = set(network.line_names())
    if not station_names:
        errors.append("No stations loaded")
    for line in REQUIRED_MAIN_LINES:
        if line not in line_names:
            errors.append(f"Missing main line: {line}")
    for line, station in REPRESENTATIVE_STATIONS.items():
        if network.station_number(station) is None:
            warnings.append(f"Representative station '{station}' of {line} is not in the network")

    for name in station_names:
        if not network.station_lines(name):
            warnings.append(f"Station '{name}' has no line information")

    # Connection integrity and distance accuracy.
    edges = network.graph.edges()
    if not edges:
        errors.append("No connections loaded")
    pairs = set()
    connected = set()
    for edge in edges:
        src = network.name_of(edge.source)
        dst = network.name_of(edge.dest)
        label = f"{src} -> {dst} ({edge.line})"
        pairs.add((edge.source, edge.dest))
        connected.add(edge.source)
        connected.add(edge.dest)
        if edge.source == edge.dest:
            errors.append(f"Self-loop connection at {label}")
        if isinstance(edge.distance, bool) or not isinstance(edge.distance, (int, float)) or edge.distance <= 0:
            errors.append(f"Invalid distance {edge.distance} on {label}")
        elif edge.distance > MAX_PLAUSIBLE_SEGMENT_METERS:
            warnings.append(f"Suspicious distance {edge.distance} m on {label}")
        for endpoint in (src, dst):
            if edge.line not in network.station_lines(endpoint):
                errors.append(f"Station '{endpoint}' is not listed as served by '{edge.line}' ({label})")

    one_way = sum(1 for a, b in pairs if (b, a) not in pairs)
    if one_way:
        warnings.append(f"{one_way} connection(s) have no reverse direction")

    for number in network.number_to_station:
        if number not in connected:
            warnings.append(f"Station '{network.name_of(number)}' has no connections")

    messages = [f"ERROR: {msg}" for msg in errors] + [f"WARNING: {msg}" for msg in warnings]
    messages.append(
        f"Checked {len(station_names)} stations, {len(edges)} connections, "
        f"{len(line_names)} lines: {'PASSED' if not errors else 'FAILED'}"
    )
    return IntegrityReport(passed=not errors, messages=messages)


def format_integrity_report(report):
    """Return a human-readable text version of an IntegrityReport."""
    lines = [f"Data integrity check at {report.checked_at:%Y-%m-%d %H:%M:%S}"]
    lines.extend(report.messages)
    lines.append("Result: PASSED" if report.passed else "Result: FAILED")
    return "\n".join(lines)
