"""Data integrity checks for the subway network (triggered by --check_data)."""

from models import Graph  # noqa: F401  (documents the graph type used)

# Main lines that must be represented in the dataset.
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

# Representative stations that should appear in the dataset (warnings only).
REPRESENTATIVE_STATIONS = (
    "苹果园",
    "西直门",
    "国贸",
    "宋家庄",
    "海淀五路居",
    "鼓楼大街",
    "西二旗",
    "亦庄火车站",
    "郭公庄",
    "首都机场",
)

# Plausible range for a single inter-station distance (meters).
MIN_REASONABLE_DISTANCE_M = 100
MAX_REASONABLE_DISTANCE_M = 5000


class IntegrityReport:
    """Collects errors and warnings produced by the integrity checks."""

    def __init__(self):
        self.errors = []
        self.warnings = []
        self.station_count = 0
        self.connection_count = 0
        self.line_count = 0

    @property
    def ok(self):
        """True when no errors were found (warnings are allowed)."""
        return not self.errors

    def add_error(self, message):
        self.errors.append(message)

    def add_warning(self, message):
        self.warnings.append(message)

    def format(self):
        """Return a human-readable report."""
        out = [
            f"Data integrity check: {'PASSED' if self.ok else 'FAILED'}",
            f"Stations: {self.station_count}, connections: {self.connection_count}, "
            f"lines: {self.line_count}",
            f"Errors: {len(self.errors)}, warnings: {len(self.warnings)}",
        ]
        if self.errors:
            out.append("")
            out.append("Errors:")
            out.extend(f"  [ERROR] {item}" for item in self.errors)
        if self.warnings:
            out.append("")
            out.append("Warnings:")
            out.extend(f"  [WARN] {item}" for item in self.warnings)
        return "\n".join(out)


def _norm(text):
    return "".join(text.split()).casefold()


def _check_coverage(network, report):
    available = {_norm(line) for line in network.lines()}
    for line in MAIN_LINES:
        if _norm(line) not in available:
            report.add_error(f"main line '{line}' is missing from the network data")
    for station in REPRESENTATIVE_STATIONS:
        if network.standardize_station_name(station) is None:
            report.add_warning(f"representative station '{station}' is not in the network data")


def _check_stations(network, report):
    graph = network.graph
    touched = {}
    for edge in graph.edges():
        touched.setdefault(edge.source, set()).add(edge.line)
        touched.setdefault(edge.dest, set()).add(edge.line)

    for name in network.station_names():
        number = network.station_number(name)
        lines = network.station_lines(name)
        if not lines:
            report.add_error(f"station '{name}' is not assigned to any line")
        if number not in touched:
            report.add_warning(f"station '{name}' has no connections")
            continue
        for line in lines:
            if line not in touched[number]:
                report.add_warning(
                    f"station '{name}' lists line '{line}' but has no connection on it"
                )

    for edge in graph.edges():
        for number in (edge.source, edge.dest):
            name = network.get_station_name(number)
            if edge.line not in network.station_lines(name):
                report.add_warning(
                    f"connection on '{edge.line}' touches station '{name}' "
                    f"which is not registered on that line"
                )


def _check_connections(network, report):
    seen = set()
    for edge in network.graph.edges():
        source = network.get_station_name(edge.source)
        dest = network.get_station_name(edge.dest)
        label = f"{source} - {dest} ({edge.line})"
        if edge.weight <= 0:
            report.add_error(f"connection {label} has non-positive distance {edge.weight}")
        elif not (MIN_REASONABLE_DISTANCE_M <= edge.weight <= MAX_REASONABLE_DISTANCE_M):
            report.add_warning(
                f"connection {label} has distance {edge.weight} m outside the expected range "
                f"{MIN_REASONABLE_DISTANCE_M}-{MAX_REASONABLE_DISTANCE_M} m"
            )
        key = (min(edge.source, edge.dest), max(edge.source, edge.dest), edge.line)
        if key in seen:
            report.add_error(f"duplicate connection {label}")
        seen.add(key)


def _check_connectivity(network, report):
    components = network.graph.connected_components()
    if len(components) > 1:
        for component in components:
            names = sorted(network.get_station_name(number) for number in component)
            report.add_warning(
                f"network is disconnected: component of {len(names)} station(s), "
                f"e.g. {', '.join(names[:5])}"
            )


def run_integrity_check(network):
    """Run all integrity checks and return an IntegrityReport."""
    report = IntegrityReport()
    report.station_count = len(network.station_names())
    report.connection_count = network.graph.E()
    report.line_count = len(network.lines())
    _check_coverage(network, report)
    _check_stations(network, report)
    _check_connections(network, report)
    _check_connectivity(network, report)
    return report
