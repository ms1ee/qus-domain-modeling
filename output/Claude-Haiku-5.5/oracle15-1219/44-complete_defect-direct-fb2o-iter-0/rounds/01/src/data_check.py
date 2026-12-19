"""Data integrity checks for the subway dataset (triggered by --check_data)."""

from collections import deque

# Main lines that must be represented in the connection data (PRD section 4.1).
REQUIRED_LINES = (
    "Line 1", "Line 2", "Line 4", "Line 5", "Line 6", "Line 8", "Line 10",
    "Line 13", "Line 14", "Line 15", "Changping Line", "Yizhuang Line",
    "Fangshan Line", "Airport Line",
)

# Representative stations used to verify station data coverage.
REPRESENTATIVE_STATIONS = (
    "Pingguoyuan", "Xizhimen", "Dongdan", "Guomao", "Sihui", "Xierqi",
    "Beijing Railway Station", "Tian'anmen East",
)

# Plausible range for a single inter-station distance, in meters.
MIN_PLAUSIBLE_DISTANCE = 100
MAX_PLAUSIBLE_DISTANCE = 10000


class IntegrityReport:
    """Collected results of a data integrity check."""

    def __init__(self):
        self.errors = []
        self.warnings = []

    @property
    def passed(self):
        """True when no errors were found (warnings do not fail the check)."""
        return not self.errors

    def render(self):
        """Return a human-readable multi-line report."""
        out = ["Subway data integrity check"]
        if not self.errors and not self.warnings:
            out.append("All checks passed.")
        for message in self.errors:
            out.append(f"  [ERROR] {message}")
        for message in self.warnings:
            out.append(f"  [WARN]  {message}")
        out.append("Result: PASSED" if self.passed else "Result: FAILED")
        return "\n".join(out)


def _connected_components(graph):
    seen = set()
    components = []
    for vertex in graph.vertices():
        if vertex in seen:
            continue
        seen.add(vertex)
        queue = deque([vertex])
        component = []
        while queue:
            node = queue.popleft()
            component.append(node)
            for edge in graph.adjacent(node):
                if edge.dest not in seen:
                    seen.add(edge.dest)
                    queue.append(edge.dest)
        components.append(component)
    return components


def _check_coverage(network, report):
    connections = network.data.get("connections", [])
    connection_lines = {conn["line"] for conn in connections}
    for line in REQUIRED_LINES:
        if line not in connection_lines:
            report.errors.append(f"main line '{line}' has no connections in the dataset")

    for name in REPRESENTATIVE_STATIONS:
        if network.resolve_station(name) is None:
            report.warnings.append(f"representative station '{name}' is not in the dataset")

    for name, lines in network.declared_lines.items():
        if not lines:
            report.warnings.append(f"station '{name}' is not assigned to any line")


def _check_connections(network, report):
    declared_names = {entry["name"] for entry in network.data.get("stations", [])}
    seen_pairs = set()
    for index, conn in enumerate(network.data.get("connections", [])):
        source, dest, line = conn.get("source"), conn.get("dest"), conn.get("line")
        label = f"connection #{index} ({source} - {dest}, {line})"
        if source not in declared_names:
            report.errors.append(f"{label}: source station is not in the station list")
        if dest not in declared_names:
            report.errors.append(f"{label}: destination station is not in the station list")
        if source == dest:
            report.errors.append(f"{label}: self-loop connection")
            continue
        for endpoint in (source, dest):
            declared = network.declared_lines.get(endpoint)
            if declared is not None and declared and line not in declared:
                report.warnings.append(
                    f"{label}: line '{line}' is not listed for station '{endpoint}'")
        key = (frozenset((source, dest)), line)
        if key in seen_pairs:
            report.warnings.append(f"{label}: duplicate connection")
        seen_pairs.add(key)

    components = _connected_components(network.graph)
    if len(components) > 1:
        report.warnings.append(
            f"network is split into {len(components)} disconnected components")
    for component in components:
        if len(component) == 1:
            name = network.name_of(component[0])
            report.warnings.append(f"station '{name}' has no connections")


def _check_distances(network, report):
    for index, conn in enumerate(network.data.get("connections", [])):
        label = f"connection #{index} ({conn.get('source')} - {conn.get('dest')})"
        distance = conn.get("distance")
        if not isinstance(distance, int) or isinstance(distance, bool) or distance <= 0:
            report.errors.append(f"{label}: distance must be a positive integer, got {distance!r}")
            continue
        if distance < MIN_PLAUSIBLE_DISTANCE or distance > MAX_PLAUSIBLE_DISTANCE:
            report.warnings.append(
                f"{label}: distance {distance} m is outside the plausible range "
                f"[{MIN_PLAUSIBLE_DISTANCE}, {MAX_PLAUSIBLE_DISTANCE}] m")

    # Same station pair and line with conflicting distances.
    distances = {}
    for conn in network.data.get("connections", []):
        key = (frozenset((conn.get("source"), conn.get("dest"))), conn.get("line"))
        value = conn.get("distance")
        if key in distances and distances[key] != value:
            report.warnings.append(
                f"conflicting distances for {conn.get('source')} - {conn.get('dest')} "
                f"on {conn.get('line')}: {distances[key]} m vs {value} m")
        distances[key] = value


def check_data_integrity(network):
    """Run all integrity checks on a ``SubwayNetwork``.

    Returns:
        IntegrityReport: The collected errors and warnings.
    """
    report = IntegrityReport()
    _check_coverage(network, report)
    _check_connections(network, report)
    _check_distances(network, report)
    return report
