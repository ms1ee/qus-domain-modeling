"""Data integrity checks for the subway network."""

from dataclasses import dataclass, field

# Representative stations of main lines used for coverage checks.
REPRESENTATIVE_STATIONS = {
    "Line 1": ["苹果园", "国贸"],
    "Line 2": ["西直门", "建国门"],
    "Line 4": ["圆明园", "北京南站"],
    "Line 5": ["天通苑北", "宋家庄"],
    "Line 10": ["巴沟"],
    "Line 13": ["西二旗", "东直门"],
}

# Main lines that are expected to be present in the dataset.
EXPECTED_MAIN_LINES = [
    "Line 1", "Line 2", "Line 4", "Line 5", "Line 6", "Line 8", "Line 10",
    "Line 13", "Line 14", "Line 15", "Changping Line", "Yizhuang Line",
    "Fangshan Line", "Airport Line",
]

# Plausible range for distances between adjacent stations (meters).
MIN_PLAUSIBLE_DISTANCE_M = 50
MAX_PLAUSIBLE_DISTANCE_M = 10000


@dataclass
class IntegrityReport:
    """Outcome of an integrity check.

    Attributes:
        errors: problems that make the data inconsistent.
        warnings: suspicious or incomplete data.
        info: summary lines.
    """

    errors: list = field(default_factory=list)
    warnings: list = field(default_factory=list)
    info: list = field(default_factory=list)

    @property
    def ok(self):
        """True when no errors were found."""
        return not self.errors

    def render(self):
        """Return the report as multi-line text."""
        out = ["Data integrity check", "-" * 40]
        out.extend(self.info)
        out.append(f"Errors: {len(self.errors)}")
        out.extend(f"  [ERROR] {item}" for item in self.errors)
        out.append(f"Warnings: {len(self.warnings)}")
        out.extend(f"  [WARN] {item}" for item in self.warnings)
        out.append("Result: " + ("PASSED" if self.ok else "FAILED"))
        return "\n".join(out)


def check_integrity(network):
    """Run coverage, connection, distance and connectivity checks.

    Args:
        network: a ``SubwayNetwork``.

    Returns:
        IntegrityReport
    """
    report = IntegrityReport()
    graph = network.graph
    report.info.append(f"Stations: {network.station_count}, connections: {graph.num_edges}, "
                       f"lines: {len(network.line_names())}")

    # Problems detected while building the network from raw data.
    for issue in network.build_issues:
        report.errors.append(issue)

    # Coverage of representative stations.
    for line, stations in REPRESENTATIVE_STATIONS.items():
        missing = [name for name in stations if network.resolve_station_name(name) is None]
        if missing:
            report.warnings.append(f"Representative station(s) of {line} missing: {', '.join(missing)}")

    # Coverage of expected main lines.
    for line in EXPECTED_MAIN_LINES:
        if network.resolve_line_name(line) is None:
            report.warnings.append(f"Main line '{line}' not found in dataset")

    # Station line lists.
    for name in network.stations():
        if not network.graph.station_lines.get(name):
            report.warnings.append(f"Station '{name}' has no line information")

    # Isolated stations.
    for number in graph.vertices():
        if not graph.adjacent(number):
            report.warnings.append(f"Station '{network.station_name(number)}' has no connections")

    # Distance accuracy.
    for edge in graph.edges():
        label = (f"{network.station_name(edge.source)} - {network.station_name(edge.dest)} "
                 f"({edge.line})")
        if edge.distance <= 0:
            report.errors.append(f"Non-positive distance on {label}: {edge.distance}")
        elif not (MIN_PLAUSIBLE_DISTANCE_M <= edge.distance <= MAX_PLAUSIBLE_DISTANCE_M):
            report.warnings.append(f"Suspicious distance on {label}: {edge.distance} m")

    # Connectivity.
    components = graph.connected_components()
    if len(components) > 1:
        sizes = sorted((len(c) for c in components), reverse=True)
        report.warnings.append(f"Network has {len(components)} disconnected components "
                               f"(sizes: {sizes})")
    return report
