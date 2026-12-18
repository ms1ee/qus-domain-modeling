"""Data integrity checks for the subway network (``--check_data``)."""

from dataclasses import dataclass, field

#: Lines that must be present in a complete network.
MAIN_LINES = [
    "Line 1", "Line 2", "Line 4", "Line 5", "Line 6", "Line 8", "Line 10",
    "Line 13", "Line 14", "Line 15", "Changping Line", "Yizhuang Line",
    "Fangshan Line", "Airport Line",
]

#: Representative stations expected on the main lines.
REPRESENTATIVE_STATIONS = {
    "Line 1": ["Pingguoyuan", "Tiananmen West"],
    "Line 2": ["Xizhimen", "Dongzhimen"],
    "Line 4": ["Beijing Zoo"],
    "Line 5": ["Songjiazhuang"],
    "Line 10": ["Bagou"],
}

#: Distances outside this range (meters) are reported as suspicious.
MIN_PLAUSIBLE_DISTANCE = 100
MAX_PLAUSIBLE_DISTANCE = 10000


@dataclass
class IntegrityReport:
    """Collected integrity findings."""

    errors: list = field(default_factory=list)
    warnings: list = field(default_factory=list)

    @property
    def ok(self):
        """True when no errors were found (warnings are allowed)."""
        return not self.errors

    def to_text(self):
        """Render the findings as text."""
        lines = ["Data integrity check"]
        lines.append(f"Errors: {len(self.errors)}")
        for item in self.errors:
            lines.append(f"  [ERROR] {item}")
        lines.append(f"Warnings: {len(self.warnings)}")
        for item in self.warnings:
            lines.append(f"  [WARN] {item}")
        lines.append("Result: PASSED" if self.ok else "Result: FAILED")
        return "\n".join(lines)


def _check_coverage(network, report):
    available = set(network.line_names())
    for line in MAIN_LINES:
        if line not in available:
            report.warnings.append(f"main line '{line}' not found in the network")
    for line, stations in REPRESENTATIVE_STATIONS.items():
        for station in stations:
            if not network.has_station(station):
                report.warnings.append(
                    f"representative station '{station}' of {line} is missing"
                )


def _check_connections(network, report):
    declared = set(network.declared_station_names())
    connections = network.connections()
    all_keys = set()
    for conn in connections:
        all_keys.add((conn["source"], conn["dest"], conn["line"]))

    seen = set()
    for conn in connections:
        source, dest, line = conn["source"], conn["dest"], conn["line"]
        label = f"{source} -> {dest} ({line})"
        if source == dest:
            report.errors.append(f"self-loop connection at '{source}'")
        if (source, dest, line) in seen:
            report.errors.append(f"duplicate connection {label}")
        seen.add((source, dest, line))

        for name in (source, dest):
            if name not in declared:
                report.warnings.append(f"station '{name}' used by {label} is not declared")
            elif line not in network.declared_lines(name):
                report.warnings.append(f"line '{line}' not declared for station '{name}'")

        if (dest, source, line) not in all_keys:
            report.warnings.append(f"missing reverse direction for {label}")

        distance = conn["distance"]
        if not isinstance(distance, int) or isinstance(distance, bool):
            report.errors.append(f"distance of {label} is not an integer")
        elif distance <= 0:
            report.errors.append(f"distance of {label} must be positive, got {distance}")
        elif not (MIN_PLAUSIBLE_DISTANCE <= distance <= MAX_PLAUSIBLE_DISTANCE):
            report.warnings.append(f"distance of {label} looks suspicious: {distance} m")


def _check_stations_and_connectivity(network, report):
    connections = network.connections()
    names_with_edges = set()
    adjacency = {}
    for conn in connections:
        names_with_edges.add(conn["source"])
        names_with_edges.add(conn["dest"])
        adjacency.setdefault(conn["source"], set()).add(conn["dest"])
        adjacency.setdefault(conn["dest"], set()).add(conn["source"])

    for name in network.declared_station_names():
        if name not in names_with_edges:
            report.warnings.append(f"station '{name}' has no connections")
        if not network.declared_lines(name):
            report.warnings.append(f"station '{name}' has no declared lines")

    nodes = set(network.station_names())
    visited = set()
    components = 0
    for start in nodes:
        if start in visited:
            continue
        components += 1
        stack = [start]
        visited.add(start)
        while stack:
            current = stack.pop()
            for neighbour in adjacency.get(current, ()):
                if neighbour not in visited:
                    visited.add(neighbour)
                    stack.append(neighbour)
    if components > 1:
        report.warnings.append(f"network is split into {components} disconnected components")


def check_network(network):
    """Run all integrity checks and return an :class:`IntegrityReport`."""
    report = IntegrityReport()
    _check_coverage(network, report)
    _check_connections(network, report)
    _check_stations_and_connectivity(network, report)
    return report


def run_check(network):
    """Run the checks and return ``(ok, text)`` for display."""
    report = check_network(network)
    return report.ok, report.to_text()
