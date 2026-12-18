"""Data integrity checks for the subway dataset (used by ``--check_data``)."""

from collections import deque

from network import SubwayNetwork

# Main lines that must be represented in the dataset.
MAIN_LINES = (
    "Line 1", "Line 2", "Line 4", "Line 5", "Line 6", "Line 8", "Line 10",
    "Line 13", "Line 14", "Line 15", "Changping Line", "Yizhuang Line",
    "Fangshan Line", "Airport Line",
)

# Representative stations expected on some main lines (reported as warnings).
REPRESENTATIVE_STATIONS = {
    "Line 1": ("Pingguoyuan",),
    "Line 2": ("Xizhimen",),
    "Line 4": ("Beijing Zoo",),
    "Line 5": ("Songjiazhuang",),
}

# Plausible range for inter-station distances in meters.
MIN_PLAUSIBLE_DISTANCE = 100
MAX_PLAUSIBLE_DISTANCE = 5000


class IntegrityReport:
    """Collected results of a data integrity check."""

    def __init__(self):
        self.errors = []
        self.warnings = []
        self.notes = []

    @property
    def ok(self):
        """True when no errors were found (warnings are allowed)."""
        return not self.errors

    def format(self):
        """Return a human-readable multi-line report."""
        lines = [f"Data integrity check: {'PASSED' if self.ok else 'FAILED'}"]
        for note in self.notes:
            lines.append(f"  [info] {note}")
        for warning in self.warnings:
            lines.append(f"  [warning] {warning}")
        for error in self.errors:
            lines.append(f"  [error] {error}")
        return "\n".join(lines)


def _check_declared_stations(data, report):
    """Verify that every connection endpoint is a declared station."""
    declared = set()
    for station in data.get("stations", []):
        if isinstance(station, dict) and "name" in station:
            declared.add(" ".join(str(station["name"]).split()))
    undeclared = set()
    for conn in data.get("connections", []):
        for key in ("source", "dest"):
            name = " ".join(str(conn.get(key, "")).split())
            if name and name not in declared:
                undeclared.add(name)
    for name in sorted(undeclared):
        report.errors.append(f"Connection refers to undeclared station '{name}'")


def _check_line_coverage(network, report):
    """Verify that all main lines are present and representative stations exist."""
    lines = set(network.all_lines())
    for line in MAIN_LINES:
        if line not in lines:
            report.errors.append(f"Main line '{line}' is missing from the dataset")
        else:
            count = sum(1 for lst in network.graph.station_lines.values() if line in lst)
            report.notes.append(f"{line}: {count} stations")
    for line, stations in REPRESENTATIVE_STATIONS.items():
        for station in stations:
            if not network.has_station(station):
                report.warnings.append(
                    f"Representative station '{station}' of {line} is not in the dataset")


def _check_connections(data, network, report):
    """Verify distances, duplicates, self-loops and line consistency of connections."""
    seen = set()
    for index, conn in enumerate(data.get("connections", [])):
        source = " ".join(str(conn.get("source", "")).split())
        dest = " ".join(str(conn.get("dest", "")).split())
        line = " ".join(str(conn.get("line", "")).split())
        label = f"{source} - {dest} ({line})"

        distance = conn.get("distance")
        if not isinstance(distance, int) or isinstance(distance, bool) or distance <= 0:
            report.errors.append(f"Connection {index} {label} has invalid distance {distance!r}")
        elif distance < MIN_PLAUSIBLE_DISTANCE or distance > MAX_PLAUSIBLE_DISTANCE:
            report.warnings.append(
                f"Connection {label} distance {distance} m is outside plausible range")

        if source == dest:
            report.errors.append(f"Connection {index} links station '{source}' to itself")

        key = (frozenset((source, dest)), line)
        if key in seen:
            report.warnings.append(f"Duplicate connection {label}")
        seen.add(key)

        if network.has_station(source) and line not in network.lines_of(source):
            report.warnings.append(f"Station '{source}' does not list line '{line}'")
        if network.has_station(dest) and line not in network.lines_of(dest):
            report.warnings.append(f"Station '{dest}' does not list line '{line}'")


def _check_connectivity(network, report):
    """Verify that every station has connections and the network is connected."""
    graph = network.graph
    isolated = [name for name, number in network.station_to_number.items()
                if not graph.edges_from(number)]
    for name in sorted(isolated):
        report.warnings.append(f"Station '{name}' has no connections")

    visited = set()
    components = 0
    for number in graph.vertices():
        if number in visited:
            continue
        components += 1
        queue = deque([number])
        visited.add(number)
        while queue:
            current = queue.popleft()
            for edge in graph.edges_from(current):
                if edge.dest not in visited:
                    visited.add(edge.dest)
                    queue.append(edge.dest)
    if components > 1:
        report.warnings.append(f"Network is split into {components} disconnected components")
    report.notes.append(
        f"{network.graph.num_vertices} stations, {network.graph.num_edges} connections, "
        f"{len(network.transfer_stations())} transfer stations")


def check_data_integrity(data, network=None) -> IntegrityReport:
    """Run all data integrity checks and return the report.

    Args:
        data: The raw dataset dictionary.
        network: Optional pre-built ``SubwayNetwork`` for ``data``.

    Returns:
        An ``IntegrityReport`` describing errors, warnings and notes.
    """
    report = IntegrityReport()
    if network is None:
        try:
            network = SubwayNetwork(data)
        except ValueError as exc:
            report.errors.append(f"Cannot build network: {exc}")
            return report
    _check_declared_stations(data, report)
    _check_line_coverage(network, report)
    _check_connections(data, network, report)
    _check_connectivity(network, report)
    return report
