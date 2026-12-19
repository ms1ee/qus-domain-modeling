"""Data integrity checking and persistence for the subway network."""

from collections import Counter

from data_loader import save_subway_data

REQUIRED_MAIN_LINES = (
    "Line 1", "Line 2", "Line 4", "Line 5", "Line 6", "Line 8", "Line 10",
    "Line 13", "Line 14", "Line 15", "Changping Line", "Yizhuang Line",
    "Fangshan Line", "Airport Line",
)
MAX_REASONABLE_DISTANCE = 5000  # meters between adjacent stations


class IntegrityReport:
    """Collects errors and warnings from an integrity check."""

    def __init__(self):
        self.errors = []
        self.warnings = []

    @property
    def ok(self):
        """True if there are no errors (warnings are allowed)."""
        return not self.errors

    def error(self, message):
        self.errors.append(message)

    def warn(self, message):
        self.warnings.append(message)

    def render(self):
        """Return a printable summary of the report."""
        lines = [f"Data integrity check: {'PASSED' if self.ok else 'FAILED'}",
                 f"Errors: {len(self.errors)}, Warnings: {len(self.warnings)}"]
        for msg in self.errors:
            lines.append(f"  [ERROR] {msg}")
        for msg in self.warnings:
            lines.append(f"  [WARN]  {msg}")
        return "\n".join(lines)


def check_data_integrity(network):
    """Run coverage, connection and distance checks on a network.

    Args:
        network: A ``SubwayNetwork`` instance.

    Returns:
        IntegrityReport: The collected findings.
    """
    report = IntegrityReport()

    # Coverage of main lines
    for line in REQUIRED_MAIN_LINES:
        stations = network.line_stations(line)
        if not stations:
            report.error(f"Main line '{line}' has no stations in the network")
        elif len(stations) < 2:
            report.warn(f"Main line '{line}' has only one station")

    # Station declaration and line assignment
    for name in sorted(network.undeclared_stations):
        report.error(f"Connection references station '{name}' not declared in station data")
    for name in network.station_names():
        if not network.station_lines.get(name):
            report.warn(f"Station '{name}' is not assigned to any line")

    # Connection integrity and distance accuracy
    pair_counts = Counter()
    triple_counts = Counter()
    connected = set()
    for conn in network.connections:
        a, b, line, dist = conn["source"], conn["dest"], conn["line"], conn["distance"]
        pair_counts[(a, b)] += 1
        triple_counts[(a, b, line)] += 1
        connected.add(a)
        connected.add(b)
        for name in (a, b):
            if line not in network.station_lines.get(name, []):
                report.warn(f"Station '{name}' is not registered on line '{line}'")
        if isinstance(dist, bool) or not isinstance(dist, int) or dist <= 0:
            report.error(f"Invalid distance {dist!r} between '{a}' and '{b}' on '{line}'")
        elif dist > MAX_REASONABLE_DISTANCE:
            report.warn(f"Unusually long distance {dist} m between '{a}' and '{b}' on '{line}'")

    for (a, b, line), count in triple_counts.items():
        if count > 1:
            report.warn(f"Duplicate connection '{a}' -> '{b}' on '{line}' ({count} times)")

    for (a, b) in pair_counts:
        if a != b and (b, a) not in pair_counts:
            report.warn(f"One-way connection '{a}' -> '{b}' has no reverse direction")

    for name in network.station_names():
        if name not in connected:
            report.warn(f"Station '{name}' has no connections")

    return report


def save_network(network, path):
    """Persist the current network state to the dataset JSON format."""
    stations = [{"name": name, "lines": list(network.station_lines.get(name, []))}
                for name in network.station_names()]
    connections = [dict(conn) for conn in network.connections]
    save_subway_data({"stations": stations, "connections": connections}, path)
